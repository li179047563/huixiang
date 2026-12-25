"""会员 API（挂载前缀 /api/membership）。

三级权益见 services/entitlement.TIERS；到期降级只冻结权益、不删数据。
无微信支付商户号时下单/回调走明确标注的 mock（见 services/payment）。
"""
from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.core.deps import current_user
from app.db import get_db
from app.models import User
from app.models.billing import Order  # noqa: F401  import 注册 billing 模型
from app.services import entitlement, payment

router = APIRouter()


class OrderIn(BaseModel):
    tier: str = Field(description="member / premium")
    period: str = Field(default="month", description="month / year")


def _order_out(o: Order) -> dict:
    return {
        "id": o.id,
        "out_trade_no": o.out_trade_no,
        "tier": o.tier,
        "period": o.period,
        "duration_days": o.duration_days,
        "amount_cents": o.amount_cents,
        "currency": o.currency,
        "status": o.status,
        "provider": o.provider,
        "mock": o.provider == "mock",
        "paid_at": o.paid_at.isoformat() if o.paid_at else None,
        "created_at": o.created_at.isoformat() if o.created_at else None,
    }


@router.get("/tiers")
def list_tiers():
    """三级权益与价格（公开）。"""
    return {"tiers": [entitlement.TIERS[k].to_dict() for k in ("free", "member", "premium")]}


@router.get("/me")
def my_membership(db: Session = Depends(get_db), user: User = Depends(current_user)):
    """当前订阅 + 权益 + 本月用量。查询时自动处理到期降级（保留数据）。"""
    sub, downgraded = entitlement.apply_expiry_downgrade(db, user)
    if downgraded:
        db.commit()
    cfg = entitlement.TIERS[sub.tier]
    return {
        "tier": sub.tier,
        "tier_name": cfg.name,
        "expires_at": sub.expires_at.isoformat() if sub.expires_at else None,
        "just_downgraded": downgraded,
        "entitlements": cfg.to_dict()["entitlements"],
        "usage": entitlement.usage_summary(db, user),
        # 降级说明：超额存量（角色/音色/知识库）保留但冻结新建，见 usage.frozen_excess
        "data_retained_on_downgrade": True,
    }


@router.post("/orders", status_code=201)
def create_order(
    body: OrderIn, db: Session = Depends(get_db), user: User = Depends(current_user)
):
    """微信支付下单骨架：无商户号时返回 mock 支付参数。"""
    try:
        order = payment.create_order(db, user, body.tier, body.period)
    except ValueError as e:
        raise HTTPException(422, str(e))
    db.commit()
    db.refresh(order)
    try:
        params = payment.pay_params(order, user)
    except NotImplementedError as e:
        raise HTTPException(501, str(e))
    return {"order": _order_out(order), "pay_params": params}


@router.get("/orders/{order_id}")
def get_order(
    order_id: str, db: Session = Depends(get_db), user: User = Depends(current_user)
):
    order = db.query(Order).filter_by(id=order_id, user_id=user.id).first()
    if not order:
        raise HTTPException(404, "订单不存在")
    return _order_out(order)


@router.post("/mock-pay/{order_id}")
def mock_pay(
    order_id: str, db: Session = Depends(get_db), user: User = Depends(current_user)
):
    """【仅 mock 模式】模拟支付成功，内部走与回调相同的落账逻辑。配置商户号后禁用。"""
    if payment.wechat_pay_configured():
        raise HTTPException(403, "已配置真实商户号，mock 支付已禁用")
    order = db.query(Order).filter_by(id=order_id, user_id=user.id).first()
    if not order:
        raise HTTPException(404, "订单不存在")
    order, applied = payment.apply_payment_success(
        db, order, provider_trade_no=f"mock-txn-{order.out_trade_no}",
        raw_callback={"mock": True, "via": "mock-pay"},
    )
    db.commit()
    return {"order": _order_out(order), "applied": applied, "mock": True}


@router.post("/pay-callback")
async def pay_callback(request: Request, db: Session = Depends(get_db)):
    """微信支付回调骨架。

    - 配置了商户号：真实回调需验签+解密，尚未实现，返回 501（不伪造成功）。
    - mock 模式：接受 {out_trade_no, transaction_id, trade_state, amount_cents}，
      校验金额与订单一致后落账；重复回调幂等。
    返回微信支付约定的 {code, message} 格式。
    """
    if payment.wechat_pay_configured():
        raise HTTPException(501, "真实微信支付回调验签尚未实现（TODO 平台证书验签+AES-GCM 解密）")
    try:
        body = await request.json()
    except Exception:
        raise HTTPException(400, "回调报文不是合法 JSON")
    order = db.query(Order).filter_by(out_trade_no=body.get("out_trade_no")).first()
    if not order:
        return {"code": "FAIL", "message": "订单不存在"}
    if body.get("trade_state") != "SUCCESS":
        return {"code": "SUCCESS", "message": "非成功状态，已忽略"}
    if body.get("amount_cents") is not None and body["amount_cents"] != order.amount_cents:
        return {"code": "FAIL", "message": "金额不一致"}
    payment.apply_payment_success(
        db, order, provider_trade_no=body.get("transaction_id"), raw_callback=body
    )
    db.commit()
    return {"code": "SUCCESS", "message": "成功"}
