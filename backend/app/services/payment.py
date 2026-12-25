"""会员支付服务：微信支付下单/回调骨架。

无微信支付商户号（环境变量 WECHAT_PAY_MCH_ID 未配置）时走明确标注的 mock：
下单返回 mock 支付参数，回调接受 mock 报文格式。配置商户号后，
真实下单签名与回调验签尚未实现，会明确抛 NotImplementedError / 返回 501，
绝不伪造真实支付成功。

TODO 接真实微信支付（JSAPI）：
- 下单：POST https://api.mch.weixin.qq.com/v3/pay/transactions/jsapi，
  商户私钥签名（WECHAT_PAY_PRIVATE_KEY / 证书序列号），返回 prepay_id 后
  再组装小程序调起支付参数（timeStamp/nonceStr/package/signType/paySign）。
- 回调：用微信支付平台证书验签 + AES-256-GCM 解密 resource，
  校验 appid/mchid/金额后走本模块 apply_payment_success。
"""
import json
import os
import secrets
from datetime import datetime, timedelta, timezone

from sqlalchemy.orm import Session

from app.models import User
from app.models.billing import Order
from app.services import entitlement

PERIOD_DAYS = {"month": 30, "year": 365}


def wechat_pay_configured() -> bool:
    return bool(os.getenv("WECHAT_PAY_MCH_ID"))


def create_order(db: Session, user: User, tier: str, period: str = "month") -> Order:
    """创建会员订单。只 flush 不 commit。

    规则：只能购买 member/premium；已有更高等级且未到期时不能买低等级
    （避免权益倒退）；同级续费、升级均可。
    """
    if tier not in ("member", "premium"):
        raise ValueError("只能购买 member 或 premium")
    if period not in PERIOD_DAYS:
        raise ValueError("period 只能是 month 或 year")
    current = entitlement.effective_tier(db, user)
    if entitlement.TIER_ORDER[tier] < entitlement.TIER_ORDER[current]:
        raise ValueError(f"当前已是{entitlement.TIERS[current].name}，不能购买更低等级")

    cfg = entitlement.TIERS[tier]
    amount = cfg.price_month_cents if period == "month" else cfg.price_year_cents
    order = Order(
        user_id=user.id,
        out_trade_no="HX" + datetime.now(timezone.utc).strftime("%Y%m%d%H%M%S")
        + secrets.token_hex(6).upper(),
        tier=tier,
        period=period,
        duration_days=PERIOD_DAYS[period],
        amount_cents=amount,
        provider="wechat_pay" if wechat_pay_configured() else "mock",
        status="pending",
    )
    db.add(order)
    db.flush()
    return order


def pay_params(order: Order, user: User) -> dict:
    """小程序调起支付参数。mock 时明确标注；真实商户号下尚未实现。"""
    if order.provider == "mock":
        return {
            "mock": True,
            "provider": "mock",
            "prepay_id": f"mock-prepay-{order.out_trade_no}",
            "note": "未配置微信支付商户号（WECHAT_PAY_MCH_ID），此为 mock 支付参数，"
            "可调用 POST /api/membership/mock-pay/{order_id} 模拟支付成功",
        }
    raise NotImplementedError("真实微信支付下单尚未实现（TODO JSAPI 签名下单）")


def apply_payment_success(
    db: Session,
    order: Order,
    provider_trade_no: str | None = None,
    raw_callback: dict | None = None,
    at: datetime | None = None,
) -> tuple[Order, bool]:
    """支付成功落账：订单置 paid 并延长/开通订阅。幂等：重复回调不重复延长。

    返回 (order, 是否本次新落账)。只 flush 不 commit。
    续费同级从现有到期时间顺延；升级从现在起算（不做差价折算，TODO 产品确认）。
    """
    if order.status == "paid":
        return order, False
    at = at or datetime.now(timezone.utc)
    user = db.get(User, order.user_id)
    sub, _ = entitlement.apply_expiry_downgrade(db, user, at=at)

    base = at
    if sub.tier == order.tier and sub.expires_at is not None:
        expires = entitlement._aware(sub.expires_at)
        if expires and expires > at:
            base = expires
    sub.tier = order.tier
    sub.expires_at = base + timedelta(days=order.duration_days)

    order.status = "paid"
    order.paid_at = at
    order.provider_trade_no = provider_trade_no
    if raw_callback is not None:
        order.raw_callback_json = json.dumps(raw_callback, ensure_ascii=False)
    db.flush()
    return order, True
