"""声音 API：样本上传/质检、授权、克隆、ASR、TTS。

集成方式（由协调者在 main.py 添加，本文件只提供 router）：
    from app.api import voice
    app.include_router(voice.router, prefix="/api/voice", tags=["voice"])

约束：
- 未接真实供应商时全部走 mock 并明确标注 mock=true（见 services/voice_provider）。
- TTS 合成结果带水印、不可导出：只返回站内播放引用 playback_ref，
  不下发对象存储直链，且不提供任何导出/下载端点。
- 克隆必须有有效授权记录；授权撤销后该音色不可再合成。
- 克隆任务：默认同步执行 mock；VOICE_CLONE_ASYNC=1 时投递 Celery 任务
  voice.clone_voice，前端轮询 GET /clones/{id}。
"""
import json
import math
import os
import uuid

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.core.deps import current_user
from app.db import get_db
from app.models import RoleInstance, User
from app.models.billing import AuthorizationRecord, VoiceAsset  # noqa: F401 注册模型
from app.services import entitlement
from app.services.voice_provider import get_provider
from app.services.voice_service import execute_clone

router = APIRouter()


# ---------- 入参 ----------

class UploadUrlIn(BaseModel):
    file_name: str = Field(min_length=1, max_length=256)
    content_type: str = Field(default="audio/mpeg", max_length=64)


class SampleIn(BaseModel):
    storage_ref: str = Field(min_length=1, max_length=512,
                              description="对象存储引用，如 cos://bucket/key")
    character_id: str | None = None
    authorization_id: str | None = None
    file_name: str | None = Field(default=None, max_length=256)
    content_type: str | None = Field(default=None, max_length=64)
    size_bytes: int | None = Field(default=None, ge=0)
    duration_seconds: float | None = Field(default=None, ge=0)


class AuthorizationIn(BaseModel):
    subject_name: str = Field(min_length=1, max_length=64, description="被克隆者称呼")
    character_id: str | None = None
    relation: str | None = Field(default=None, max_length=64)
    statement: str = Field(min_length=1, max_length=2000, description="授权声明原文")
    agreed: bool = Field(description="必须为 true，表示已阅读并同意授权声明")
    method: str = "self_declaration"


class CloneIn(BaseModel):
    sample_asset_id: str
    authorization_id: str
    character_id: str | None = None


class AsrIn(BaseModel):
    storage_ref: str | None = Field(default=None, max_length=512)
    asset_id: str | None = Field(default=None, description="已上传的语音资产 id")
    duration_seconds: float | None = Field(default=None, ge=0)


class TtsIn(BaseModel):
    voice_asset_id: str = Field(description="克隆音色资产 id（kind=clone, status=ready）")
    text: str = Field(min_length=1, max_length=1000)
    character_id: str | None = None


# ---------- 工具 ----------

def _asset_out(a: VoiceAsset, include_storage_ref: bool = True) -> dict:
    out = {
        "id": a.id,
        "kind": a.kind,
        "status": a.status,
        "character_id": a.character_id,
        "file_name": a.file_name,
        "content_type": a.content_type,
        "size_bytes": a.size_bytes,
        "duration_seconds": a.duration_seconds,
        "provider": a.provider,
        "mock": a.provider == "mock",
        "provider_voice_id": a.provider_voice_id,
        "sample_asset_id": a.sample_asset_id,
        "authorization_id": a.authorization_id,
        "error_message": a.error_message,
        "watermark": a.watermark,
        "exportable": a.exportable,
        "created_at": a.created_at.isoformat() if a.created_at else None,
    }
    if a.qc_json:
        try:
            out["qc"] = json.loads(a.qc_json)
        except json.JSONDecodeError:
            out["qc"] = None
    if include_storage_ref:
        out["storage_ref"] = a.storage_ref
    return out


def _auth_out(r: AuthorizationRecord) -> dict:
    return {
        "id": r.id,
        "character_id": r.character_id,
        "subject_name": r.subject_name,
        "relation": r.relation,
        "scope": r.scope,
        "statement": r.statement,
        "method": r.method,
        "status": r.status,
        "created_at": r.created_at.isoformat() if r.created_at else None,
        "revoked_at": r.revoked_at.isoformat() if r.revoked_at else None,
    }


def _check_character(db: Session, user: User, character_id: str | None) -> None:
    if character_id is None:
        return
    if not db.query(RoleInstance).filter_by(
        id=character_id, owner_id=user.id, is_deleted=False
    ).first():
        raise HTTPException(404, "角色不存在")


def _get_asset(db: Session, user: User, asset_id: str, kind: str | None = None) -> VoiceAsset:
    q = db.query(VoiceAsset).filter_by(id=asset_id, user_id=user.id)
    if kind:
        q = q.filter_by(kind=kind)
    asset = q.first()
    if not asset:
        raise HTTPException(404, "声音资产不存在")
    return asset


def _get_active_authorization(db: Session, user: User, auth_id: str) -> AuthorizationRecord:
    record = db.query(AuthorizationRecord).filter_by(id=auth_id, user_id=user.id).first()
    if not record:
        raise HTTPException(404, "授权记录不存在")
    if record.status != "active":
        raise HTTPException(403, "授权已被撤销，不能进行声音克隆/合成")
    return record


def _quota_http(e: entitlement.QuotaExceeded) -> HTTPException:
    return HTTPException(403, detail={"code": "quota_exceeded", **e.check.to_dict()})


def _dispatch_clone(db: Session, asset: VoiceAsset) -> None:
    """投递克隆：异步模式走 Celery，否则同步执行（mock 默认）。"""
    if os.getenv("VOICE_CLONE_ASYNC", "") == "1":
        from app.tasks.voice_tasks import clone_voice_task

        try:
            result = clone_voice_task.delay(asset.id)
            asset.clone_task_id = result.id
            db.flush()
            return
        except Exception as e:  # broker 不可用：保留 cloning 状态，可 retry
            asset.error_message = f"克隆任务投递失败，可重试: {e}"
            db.flush()
            return
    execute_clone(db, asset.id)


# ---------- 上传与样本 ----------

@router.post("/upload-url")
def upload_url(body: UploadUrlIn, user: User = Depends(current_user)):
    """对象存储直传签名骨架。未接腾讯云 COS 时返回 mock 引用。

    TODO: 接 COS 后返回预签名 PUT URL + storage_ref，前端直传后调 POST /samples 登记。
    """
    if os.getenv("COS_BUCKET"):
        raise HTTPException(501, "COS 预签名上传尚未实现（TODO）")
    ref = f"mock://uploads/{user.id}/{uuid.uuid4().hex}-{body.file_name}"
    return {
        "mock": True,
        "upload_url": None,
        "storage_ref": ref,
        "note": "未配置 COS_BUCKET，此为 mock 引用；直接以该 storage_ref 调 POST /samples 登记样本",
    }


@router.post("/samples", status_code=201)
def create_sample(
    body: SampleIn, db: Session = Depends(get_db), user: User = Depends(current_user)
):
    """登记上传样本并做质检（mock：时长校验真实执行，噪音/单人检测为占位值）。"""
    _check_character(db, user, body.character_id)
    if body.authorization_id:
        _get_active_authorization(db, user, body.authorization_id)
    provider = get_provider()
    qc = provider.qc_sample(body.storage_ref, body.duration_seconds, body.content_type)
    asset = VoiceAsset(
        user_id=user.id,
        character_id=body.character_id,
        kind="sample",
        status="qc_passed" if qc.passed else "qc_failed",
        storage_ref=body.storage_ref,
        file_name=body.file_name,
        content_type=body.content_type,
        size_bytes=body.size_bytes,
        duration_seconds=body.duration_seconds,
        qc_json=json.dumps(qc.to_dict(), ensure_ascii=False),
        provider=provider.name,
        authorization_id=body.authorization_id,
    )
    db.add(asset)
    db.commit()
    db.refresh(asset)
    return _asset_out(asset)


@router.get("/assets")
def list_assets(
    kind: str | None = None,
    db: Session = Depends(get_db), user: User = Depends(current_user),
):
    q = db.query(VoiceAsset).filter_by(user_id=user.id)
    if kind:
        q = q.filter_by(kind=kind)
    rows = q.order_by(VoiceAsset.created_at.desc()).all()
    # TTS 结果不下发存储直链
    return {"items": [_asset_out(a, include_storage_ref=a.kind != "tts") for a in rows]}


@router.get("/assets/{asset_id}")
def get_asset(
    asset_id: str, db: Session = Depends(get_db), user: User = Depends(current_user)
):
    asset = _get_asset(db, user, asset_id)
    return _asset_out(asset, include_storage_ref=asset.kind != "tts")


# ---------- 授权 ----------

@router.post("/authorizations", status_code=201)
def create_authorization(
    body: AuthorizationIn, db: Session = Depends(get_db), user: User = Depends(current_user)
):
    if not body.agreed:
        raise HTTPException(422, "必须同意授权声明后才能克隆声音")
    _check_character(db, user, body.character_id)
    record = AuthorizationRecord(
        user_id=user.id,
        character_id=body.character_id,
        subject_name=body.subject_name,
        relation=body.relation,
        statement=body.statement,
        method=body.method,
        status="active",
    )
    db.add(record)
    db.commit()
    db.refresh(record)
    return _auth_out(record)


@router.get("/authorizations")
def list_authorizations(db: Session = Depends(get_db), user: User = Depends(current_user)):
    rows = (
        db.query(AuthorizationRecord)
        .filter_by(user_id=user.id)
        .order_by(AuthorizationRecord.created_at.desc())
        .all()
    )
    return {"items": [_auth_out(r) for r in rows]}


@router.get("/authorizations/{auth_id}")
def get_authorization(
    auth_id: str, db: Session = Depends(get_db), user: User = Depends(current_user)
):
    record = db.query(AuthorizationRecord).filter_by(id=auth_id, user_id=user.id).first()
    if not record:
        raise HTTPException(404, "授权记录不存在")
    return _auth_out(record)


@router.post("/authorizations/{auth_id}/revoke")
def revoke_authorization(
    auth_id: str, db: Session = Depends(get_db), user: User = Depends(current_user)
):
    """撤销授权：此后该授权下的音色不可再合成（资产保留，不删除）。"""
    from datetime import datetime, timezone

    record = db.query(AuthorizationRecord).filter_by(id=auth_id, user_id=user.id).first()
    if not record:
        raise HTTPException(404, "授权记录不存在")
    if record.status == "active":
        record.status = "revoked"
        record.revoked_at = datetime.now(timezone.utc)
        db.commit()
        db.refresh(record)
    return _auth_out(record)


# ---------- 克隆 ----------

@router.post("/clones", status_code=201)
def create_clone(
    body: CloneIn, db: Session = Depends(get_db), user: User = Depends(current_user)
):
    """发起声音克隆：样本须质检通过、授权须有效、克隆音色数不超权益。"""
    _check_character(db, user, body.character_id)
    sample = _get_asset(db, user, body.sample_asset_id, kind="sample")
    if sample.status != "qc_passed":
        raise HTTPException(422, f"样本未通过质检（当前状态 {sample.status}），不能克隆")
    auth = _get_active_authorization(db, user, body.authorization_id)
    try:
        entitlement.consume_quota(db, user, "voice_clones", 1)
    except entitlement.QuotaExceeded as e:
        raise _quota_http(e)

    asset = VoiceAsset(
        user_id=user.id,
        character_id=body.character_id or sample.character_id,
        kind="clone",
        status="cloning",
        sample_asset_id=sample.id,
        authorization_id=auth.id,
        provider=get_provider().name,
    )
    db.add(asset)
    db.flush()
    _dispatch_clone(db, asset)
    db.commit()
    db.refresh(asset)
    return _asset_out(asset)


@router.get("/clones")
def list_clones(db: Session = Depends(get_db), user: User = Depends(current_user)):
    rows = (
        db.query(VoiceAsset)
        .filter_by(user_id=user.id, kind="clone")
        .order_by(VoiceAsset.created_at.desc())
        .all()
    )
    return {"items": [_asset_out(a) for a in rows]}


@router.get("/clones/{clone_id}")
def get_clone(
    clone_id: str, db: Session = Depends(get_db), user: User = Depends(current_user)
):
    """克隆任务状态查询：cloning / ready / failed。"""
    return _asset_out(_get_asset(db, user, clone_id, kind="clone"))


@router.post("/clones/{clone_id}/retry")
def retry_clone(
    clone_id: str, db: Session = Depends(get_db), user: User = Depends(current_user)
):
    asset = _get_asset(db, user, clone_id, kind="clone")
    if asset.status == "ready":
        return _asset_out(asset)
    asset.status = "cloning"
    asset.error_message = None
    db.flush()
    _dispatch_clone(db, asset)
    db.commit()
    db.refresh(asset)
    return _asset_out(asset)


# ---------- ASR / TTS ----------

@router.post("/asr")
def transcribe(
    body: AsrIn, db: Session = Depends(get_db), user: User = Depends(current_user)
):
    """语音转文字骨架（mock 转写）。按音频时长扣减语音额度。"""
    storage_ref = body.storage_ref
    duration = body.duration_seconds
    if body.asset_id:
        asset = _get_asset(db, user, body.asset_id)
        storage_ref = storage_ref or asset.storage_ref
        duration = duration if duration is not None else asset.duration_seconds
    if not storage_ref:
        raise HTTPException(422, "需要提供 storage_ref 或 asset_id")
    seconds = max(math.ceil(duration or 0), 1)
    try:
        entitlement.consume_quota(db, user, "voice_seconds", seconds)
    except entitlement.QuotaExceeded as e:
        raise _quota_http(e)
    result = get_provider().transcribe(storage_ref)
    db.commit()
    return {
        "text": result.text,
        "confidence": result.confidence,
        "mock": result.mock,
        "duration_seconds": duration,
        "charged_seconds": seconds,
    }


@router.post("/tts", status_code=201)
def synthesize(
    body: TtsIn, db: Session = Depends(get_db), user: User = Depends(current_user)
):
    """文字转语音骨架（mock 音频引用）。

    结果带水印、不可导出，只返回站内播放引用 playback_ref，不返回存储直链。
    按估算时长（约 5 字/秒）扣减语音额度。
    """
    _check_character(db, user, body.character_id)
    voice = _get_asset(db, user, body.voice_asset_id, kind="clone")
    if voice.status != "ready" or not voice.provider_voice_id:
        raise HTTPException(422, f"音色尚未就绪（当前状态 {voice.status}）")
    if voice.authorization_id:
        _get_active_authorization(db, user, voice.authorization_id)

    provider = get_provider()
    result = provider.synthesize(voice.provider_voice_id, body.text)
    seconds = max(math.ceil(result.duration_seconds), 1)
    try:
        entitlement.consume_quota(db, user, "voice_seconds", seconds)
    except entitlement.QuotaExceeded as e:
        raise _quota_http(e)

    asset = VoiceAsset(
        user_id=user.id,
        character_id=body.character_id or voice.character_id,
        kind="tts",
        status="ready",
        storage_ref=result.storage_ref,
        duration_seconds=result.duration_seconds,
        provider=provider.name,
        provider_voice_id=voice.provider_voice_id,
        authorization_id=voice.authorization_id,
        text=body.text,
        watermark=True,
        exportable=False,
    )
    db.add(asset)
    db.commit()
    db.refresh(asset)
    return {
        "id": asset.id,
        "status": asset.status,
        "mock": result.mock,
        "duration_seconds": asset.duration_seconds,
        "charged_seconds": seconds,
        "watermark": True,
        "exportable": False,
        # 只给站内播放引用，不下发 storage_ref 直链
        "playback_ref": f"/api/voice/playback/{asset.id}",
    }


@router.get("/playback/{asset_id}")
def playback(
    asset_id: str, db: Session = Depends(get_db), user: User = Depends(current_user)
):
    """站内播放骨架：校验归属后应返回短期签名流地址（mock 时无真实音频）。

    不提供导出/下载：合成音频仅限站内播放并带水印。
    TODO: 接 COS 后返回短时效签名 URL（禁止公开直链），并在音频中嵌入水印。
    """
    asset = _get_asset(db, user, asset_id, kind="tts")
    return {
        "id": asset.id,
        "mock": asset.provider == "mock",
        "stream_url": None,
        "watermark": asset.watermark,
        "exportable": False,
        "note": "mock 模式无真实音频；真实环境返回短期签名播放地址，不可导出",
    }
