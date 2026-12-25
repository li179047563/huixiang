"""绳结 + 会员 + 声音链路测试。

自带 FastAPI app（rope/membership 按 main.py 前缀，voice 按待集成前缀 /api/voice），
用独立 sqlite 内存库并 override get_db，不依赖 main.py 是否已集成 voice 路由。
"""
import os
from datetime import datetime, timedelta, timezone

os.environ.pop("WECHAT_PAY_MCH_ID", None)  # 确保支付走 mock
os.environ.pop("VOICE_CLONE_ASYNC", None)  # 克隆同步 mock 执行
os.environ.pop("COS_BUCKET", None)
# 单独运行本文件时 app.db 的默认 Postgres URL 无驱动可用；指向临时 sqlite。
# 全量运行时 test_auth_characters 已先设置，此处 setdefault 不覆盖。
os.environ.setdefault("DATABASE_URL", "sqlite:////tmp/hx_rope_membership_voice.db")

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.api import membership, rope, voice
from app.core.security import create_token
from app.db import Base, get_db
from app.models import RoleInstance, Subscription, User
import app.models.billing  # noqa: F401 注册 billing 表
from app.services import entitlement, rope_service

engine = create_engine(
    "sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool
)
TestingSession = sessionmaker(bind=engine, autoflush=False)
Base.metadata.create_all(bind=engine)

app = FastAPI()
app.include_router(rope.router, prefix="/api/rope")
app.include_router(membership.router, prefix="/api/membership")
app.include_router(voice.router, prefix="/api/voice")


def _override_db():
    db = TestingSession()
    try:
        yield db
    finally:
        db.close()


app.dependency_overrides[get_db] = _override_db
client = TestClient(app)

_counter = 0


@pytest.fixture()
def user():
    """每个测试一个新用户（free 订阅），返回 (headers, user_id)。"""
    global _counter
    _counter += 1
    db = TestingSession()
    u = User(openid=f"test-openid-{_counter}", nickname="测试")
    db.add(u)
    db.flush()
    db.add(Subscription(user_id=u.id, tier="free"))
    db.commit()
    uid = u.id
    db.close()
    return {"Authorization": f"Bearer {create_token(uid)}"}, uid


def _set_subscription(uid, tier, expires_at):
    db = TestingSession()
    sub = db.query(Subscription).filter_by(user_id=uid).one()
    sub.tier = tier
    sub.expires_at = expires_at
    db.commit()
    db.close()


def _make_character(uid, name="妈妈"):
    db = TestingSession()
    c = RoleInstance(owner_id=uid, name=name, simple_description="温和")
    db.add(c)
    db.commit()
    cid = c.id
    db.close()
    return cid


# ---------------- 绳结 ----------------

def test_tie_today_idempotent(user):
    h, _ = user
    r1 = client.post("/api/rope", headers=h, json={"mood": "想念", "note": "今天做了红烧肉"})
    assert r1.status_code == 201, r1.text
    assert r1.json()["created"] is True
    assert r1.json()["knot"]["knot_date"] == rope_service.today_cn().isoformat()

    r2 = client.post("/api/rope", headers=h, json={})
    assert r2.status_code == 200
    assert r2.json()["created"] is False
    assert r2.json()["knot"]["id"] == r1.json()["knot"]["id"]
    assert r2.json()["knot"]["mood"] == "想念"  # 未传字段不覆盖
    assert client.get("/api/rope", headers=h).json()["total"] == 1


def test_backfill_special_and_future_rejected(user):
    h, _ = user
    past = (rope_service.today_cn() - timedelta(days=3)).isoformat()
    r = client.post("/api/rope/backfill", headers=h,
                    json={"knot_date": past, "is_special": True, "note": "妈妈生日"})
    assert r.status_code == 201 and r.json()["knot"]["is_special"] is True
    # 重复补结幂等
    r2 = client.post("/api/rope/backfill", headers=h, json={"knot_date": past})
    assert r2.status_code == 200 and r2.json()["created"] is False

    future = (rope_service.today_cn() + timedelta(days=1)).isoformat()
    assert client.post("/api/rope/backfill", headers=h,
                       json={"knot_date": future}).status_code == 422


def test_rope_list_by_month_and_patch(user):
    h, _ = user
    today = rope_service.today_cn()
    client.post("/api/rope", headers=h, json={"mood": "平静"})
    last_month_day = (today.replace(day=1) - timedelta(days=1)).isoformat()
    client.post("/api/rope/backfill", headers=h, json={"knot_date": last_month_day})

    month = today.strftime("%Y-%m")
    rows = client.get(f"/api/rope?month={month}", headers=h).json()
    assert rows["total"] == 1 and rows["items"][0]["knot_date"].startswith(month)
    assert client.get("/api/rope", headers=h).json()["total"] == 2
    assert client.get("/api/rope?month=2026-13", headers=h).status_code == 422

    knot_id = rows["items"][0]["id"]
    r = client.patch(f"/api/rope/{knot_id}", headers=h,
                     json={"mood": "感恩", "is_special": True})
    assert r.status_code == 200 and r.json()["mood"] == "感恩" and r.json()["is_special"]
    special = client.get("/api/rope?special_only=true", headers=h).json()
    assert special["total"] == 1


def test_streak_break_does_not_reset_total(user):
    h, _ = user
    today = rope_service.today_cn()
    for days_ago in (10, 9, 8, 1, 0):  # 中间断了 6 天
        d = (today - timedelta(days=days_ago)).isoformat()
        client.post("/api/rope/backfill", headers=h, json={"knot_date": d})
    stats = client.get("/api/rope/stats", headers=h).json()
    assert stats["total_knots"] == 5  # 断签不清零累计
    assert stats["current_streak"] == 2
    assert stats["longest_streak"] == 3
    assert stats["tied_today"] is True


def test_milestone_echo_at_7(user):
    h, _ = user
    today = rope_service.today_cn()
    last = None
    for days_ago in range(6, -1, -1):
        d = (today - timedelta(days=days_ago)).isoformat()
        last = client.post("/api/rope/backfill", headers=h, json={"knot_date": d}).json()
    assert last["milestone"]["threshold"] == 7
    assert "回响" in last["milestone"]["echo_text"]
    stats = client.get("/api/rope/stats", headers=h).json()
    assert stats["milestones_reached"] == [7] and stats["next_milestone"] == 30


def test_rope_character_scope_and_ownership(user):
    h, uid = user
    cid = _make_character(uid)
    r = client.post("/api/rope", headers=h, json={"character_id": cid})
    assert r.status_code == 201
    # 无角色的结与角色的结互不影响幂等
    assert client.post("/api/rope", headers=h, json={}).status_code == 201
    assert client.get(f"/api/rope/stats?character_id={cid}", headers=h).json()["total_knots"] == 1
    assert client.post("/api/rope", headers=h,
                       json={"character_id": "not-mine"}).status_code == 404
    assert client.get("/api/rope").status_code == 401


# ---------------- 会员 ----------------

def test_tiers_and_my_membership(user):
    h, _ = user
    tiers = client.get("/api/membership/tiers").json()["tiers"]
    assert [t["tier"] for t in tiers] == ["free", "member", "premium"]
    assert tiers[0]["entitlements"]["characters"] == 1
    assert tiers[2]["entitlements"]["voice_clones"] > tiers[1]["entitlements"]["voice_clones"]

    me = client.get("/api/membership/me", headers=h).json()
    assert me["tier"] == "free" and me["expires_at"] is None
    assert me["usage"]["chat"]["limit"] == entitlement.TIERS["free"].chat_monthly
    assert me["data_retained_on_downgrade"] is True


def test_mock_order_and_pay_flow_idempotent(user):
    h, _ = user
    r = client.post("/api/membership/orders", headers=h,
                    json={"tier": "member", "period": "month"})
    assert r.status_code == 201, r.text
    body = r.json()
    assert body["order"]["status"] == "pending" and body["order"]["mock"] is True
    assert body["pay_params"]["mock"] is True
    order_id = body["order"]["id"]

    paid = client.post(f"/api/membership/mock-pay/{order_id}", headers=h).json()
    assert paid["applied"] is True and paid["order"]["status"] == "paid"
    me = client.get("/api/membership/me", headers=h).json()
    assert me["tier"] == "member" and me["expires_at"] is not None
    first_expiry = me["expires_at"]

    # 重复支付/回调不重复延长
    again = client.post(f"/api/membership/mock-pay/{order_id}", headers=h).json()
    assert again["applied"] is False
    assert client.get("/api/membership/me", headers=h).json()["expires_at"] == first_expiry


def test_pay_callback_mock(user):
    h, _ = user
    order = client.post("/api/membership/orders", headers=h,
                        json={"tier": "premium", "period": "year"}).json()["order"]
    # 金额不一致拒绝落账
    bad = client.post("/api/membership/pay-callback", json={
        "out_trade_no": order["out_trade_no"], "trade_state": "SUCCESS",
        "amount_cents": 1, "transaction_id": "txn-1"}).json()
    assert bad["code"] == "FAIL"
    assert client.get("/api/membership/me", headers=h).json()["tier"] == "free"

    ok = client.post("/api/membership/pay-callback", json={
        "out_trade_no": order["out_trade_no"], "trade_state": "SUCCESS",
        "amount_cents": order["amount_cents"], "transaction_id": "txn-1"}).json()
    assert ok["code"] == "SUCCESS"
    assert client.get("/api/membership/me", headers=h).json()["tier"] == "premium"
    # 重复回调幂等
    client.post("/api/membership/pay-callback", json={
        "out_trade_no": order["out_trade_no"], "trade_state": "SUCCESS",
        "amount_cents": order["amount_cents"], "transaction_id": "txn-1"})
    # 已是高级会员不能买低等级
    assert client.post("/api/membership/orders", headers=h,
                       json={"tier": "member"}).status_code == 422
    assert client.post("/api/membership/orders", headers=h,
                       json={"tier": "free"}).status_code == 422


def test_expiry_downgrade_keeps_data(user):
    h, uid = user
    cid = _make_character(uid)
    _make_character(uid, "爷爷")
    _make_character(uid, "奶奶")
    client.post("/api/rope", headers=h, json={"character_id": cid})
    _set_subscription(uid, "member", datetime.now(timezone.utc) - timedelta(days=1))

    me = client.get("/api/membership/me", headers=h).json()
    assert me["tier"] == "free" and me["just_downgraded"] is True
    # 数据保留：3 个角色还在，只是超额冻结
    assert me["usage"]["characters"]["used"] == 3
    assert me["usage"]["characters"]["frozen_excess"] == 2
    assert client.get("/api/rope", headers=h).json()["total"] == 1
    db = TestingSession()
    assert db.query(RoleInstance).filter_by(owner_id=uid, is_deleted=False).count() == 3
    # 降级后不能再新建角色（额度预检）
    u = db.get(User, uid)
    check = entitlement.check_quota(db, u, "characters", 1)
    assert check.allowed is False and check.tier == "free"
    db.close()


def test_quota_consume_and_exceed(user):
    h, uid = user
    db = TestingSession()
    u = db.get(User, uid)
    limit = entitlement.TIERS["free"].chat_monthly
    entitlement.consume_quota(db, u, "chat", limit - 1)
    db.commit()
    check = entitlement.check_quota(db, u, "chat", 2)
    assert check.allowed is False and check.remaining == 1
    with pytest.raises(entitlement.QuotaExceeded):
        entitlement.consume_quota(db, u, "chat", 2)
    entitlement.consume_quota(db, u, "chat", 1)
    db.commit()
    assert entitlement.current_usage(db, u, "chat") == limit
    # 知识库存量额度与负数冲减
    entitlement.consume_quota(db, u, "knowledge_bytes", 1024)
    entitlement.consume_quota(db, u, "knowledge_bytes", -512)
    db.commit()
    assert entitlement.current_usage(db, u, "knowledge_bytes") == 512
    db.close()


# ---------------- 声音 ----------------

def _make_authorization(h, cid=None):
    r = client.post("/api/voice/authorizations", headers=h, json={
        "subject_name": "妈妈", "relation": "母亲", "character_id": cid,
        "statement": "我是其子女，确认有权使用该声音进行纪念陪伴克隆。", "agreed": True})
    assert r.status_code == 201, r.text
    return r.json()["id"]


def _make_sample(h, duration=60, cid=None):
    r = client.post("/api/voice/samples", headers=h, json={
        "storage_ref": "cos://bucket/sample1.wav", "character_id": cid,
        "file_name": "sample1.wav", "content_type": "audio/wav",
        "size_bytes": 102400, "duration_seconds": duration})
    assert r.status_code == 201, r.text
    return r.json()


def _make_clone(h, cid=None):
    auth_id = _make_authorization(h, cid)
    sample = _make_sample(h, cid=cid)
    r = client.post("/api/voice/clones", headers=h, json={
        "sample_asset_id": sample["id"], "authorization_id": auth_id, "character_id": cid})
    assert r.status_code == 201, r.text
    return r.json(), auth_id


def test_sample_qc_mock(user):
    h, _ = user
    ok = _make_sample(h, duration=60)
    assert ok["status"] == "qc_passed"
    assert ok["qc"]["mock"] is True
    assert ok["qc"]["noise_level"] == "low" and ok["qc"]["single_speaker"] is True

    short = _make_sample(h, duration=3)
    assert short["status"] == "qc_failed" and short["qc"]["duration_ok"] is False

    up = client.post("/api/voice/upload-url", headers=h,
                     json={"file_name": "a.wav", "content_type": "audio/wav"}).json()
    assert up["mock"] is True and up["storage_ref"].startswith("mock://")


def test_authorization_required_and_revoke(user):
    h, _ = user
    assert client.post("/api/voice/authorizations", headers=h, json={
        "subject_name": "妈妈", "statement": "声明", "agreed": False}).status_code == 422
    auth_id = _make_authorization(h)
    rows = client.get("/api/voice/authorizations", headers=h).json()["items"]
    assert len(rows) == 1 and rows[0]["status"] == "active"
    revoked = client.post(f"/api/voice/authorizations/{auth_id}/revoke", headers=h).json()
    assert revoked["status"] == "revoked" and revoked["revoked_at"]


def test_clone_flow_and_character_binding(user):
    h, uid = user
    cid = _make_character(uid)
    clone, _ = _make_clone(h, cid=cid)
    assert clone["status"] == "ready" and clone["mock"] is True
    assert clone["provider_voice_id"].startswith("mock-voice-")
    got = client.get(f"/api/voice/clones/{clone['id']}", headers=h).json()
    assert got["status"] == "ready"
    db = TestingSession()
    assert db.get(RoleInstance, cid).voice_asset_id == clone["id"]
    db.close()


def test_clone_rejects_failed_qc_and_revoked_auth(user):
    h, _ = user
    auth_id = _make_authorization(h)
    bad_sample = _make_sample(h, duration=2)
    assert client.post("/api/voice/clones", headers=h, json={
        "sample_asset_id": bad_sample["id"], "authorization_id": auth_id}).status_code == 422

    good_sample = _make_sample(h)
    client.post(f"/api/voice/authorizations/{auth_id}/revoke", headers=h)
    assert client.post("/api/voice/clones", headers=h, json={
        "sample_asset_id": good_sample["id"], "authorization_id": auth_id}).status_code == 403


def test_clone_quota_free_limit(user):
    h, _ = user
    _make_clone(h)  # free 上限 1 个音色
    auth_id = _make_authorization(h)
    sample = _make_sample(h)
    r = client.post("/api/voice/clones", headers=h, json={
        "sample_asset_id": sample["id"], "authorization_id": auth_id})
    assert r.status_code == 403
    assert r.json()["detail"]["code"] == "quota_exceeded"
    assert r.json()["detail"]["kind"] == "voice_clones"


def test_asr_tts_watermark_no_export(user):
    h, _ = user
    clone, auth_id = _make_clone(h)

    asr = client.post("/api/voice/asr", headers=h, json={
        "storage_ref": "cos://bucket/msg.wav", "duration_seconds": 12})
    assert asr.status_code == 200, asr.text
    assert asr.json()["mock"] is True and "mock" in asr.json()["text"]
    assert asr.json()["charged_seconds"] == 12

    tts = client.post("/api/voice/tts", headers=h, json={
        "voice_asset_id": clone["id"], "text": "宝贝，今天也要好好吃饭。"})
    assert tts.status_code == 201, tts.text
    body = tts.json()
    assert body["mock"] is True and body["watermark"] is True
    assert body["exportable"] is False
    assert body["playback_ref"] == f"/api/voice/playback/{body['id']}"
    assert "storage_ref" not in body  # 不下发存储直链

    playback = client.get(body["playback_ref"], headers=h).json()
    assert playback["exportable"] is False and playback["watermark"] is True
    # 无导出端点
    assert client.get(f"/api/voice/assets/{body['id']}/export", headers=h).status_code == 404
    assert client.get(f"/api/voice/export/{body['id']}", headers=h).status_code == 404

    # 语音额度已扣减（ASR 12 秒 + TTS 估算秒数）
    me = client.get("/api/membership/me", headers=h).json()
    assert me["usage"]["voice_seconds"]["used"] == 12 + body["charged_seconds"]

    # 授权撤销后不可再合成
    client.post(f"/api/voice/authorizations/{auth_id}/revoke", headers=h)
    assert client.post("/api/voice/tts", headers=h, json={
        "voice_asset_id": clone["id"], "text": "你好"}).status_code == 403


def test_voice_quota_exceeded(user):
    h, _ = user
    # free 语音额度 600 秒/月，一次 ASR 超额
    r = client.post("/api/voice/asr", headers=h, json={
        "storage_ref": "cos://bucket/long.wav", "duration_seconds": 601})
    assert r.status_code == 403
    assert r.json()["detail"]["kind"] == "voice_seconds"


def test_celery_clone_task_body(user, monkeypatch):
    """Celery 任务本体：用测试库 session 替换任务模块的 SessionLocal 后同步执行。"""
    h, uid = user
    auth_id = _make_authorization(h)
    sample = _make_sample(h)
    db = TestingSession()
    from app.models.billing import VoiceAsset
    asset = VoiceAsset(user_id=uid, kind="clone", status="cloning",
                       sample_asset_id=sample["id"], authorization_id=auth_id)
    db.add(asset)
    db.commit()
    asset_id = asset.id
    db.close()

    from app.tasks import voice_tasks
    monkeypatch.setattr(voice_tasks, "SessionLocal", TestingSession)
    result = voice_tasks.clone_voice_task.apply(args=[asset_id]).get()
    assert result["status"] == "ready"
    got = client.get(f"/api/voice/clones/{asset_id}", headers=h).json()
    assert got["status"] == "ready" and got["provider_voice_id"]
