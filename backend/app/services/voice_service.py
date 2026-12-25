"""声音业务逻辑：克隆执行（API 同步 mock 与 Celery 任务共用）。"""
import json

from sqlalchemy.orm import Session

from app.models import RoleInstance
from app.models.billing import AuthorizationRecord, VoiceAsset
from app.services.voice_provider import get_provider


def execute_clone(db: Session, clone_asset_id: str) -> VoiceAsset | None:
    """执行克隆：调供应商适配层，更新资产状态，成功后绑定角色 voice_asset_id。

    只 flush 不 commit。资产不存在返回 None；失败时 status=failed 并记录原因
    （授权被撤销、样本丢失、供应商异常）。
    """
    asset = db.get(VoiceAsset, clone_asset_id)
    if asset is None or asset.kind != "clone":
        return None
    if asset.status == "ready":
        return asset  # 幂等：已完成不重复克隆

    sample = db.get(VoiceAsset, asset.sample_asset_id) if asset.sample_asset_id else None
    auth = (
        db.get(AuthorizationRecord, asset.authorization_id)
        if asset.authorization_id
        else None
    )
    if sample is None or not sample.storage_ref:
        asset.status = "failed"
        asset.error_message = "样本不存在或缺少对象存储引用"
        db.flush()
        return asset
    if auth is None or auth.status != "active":
        asset.status = "failed"
        asset.error_message = "授权记录不存在或已被撤销"
        db.flush()
        return asset

    provider = get_provider()
    try:
        result = provider.clone_voice(sample.storage_ref, auth.id)
    except Exception as e:  # 供应商异常不吞，落到资产上供查询/重试
        asset.status = "failed"
        asset.error_message = f"供应商克隆失败: {e}"
        db.flush()
        return asset

    asset.provider = provider.name
    asset.provider_voice_id = result.provider_voice_id
    asset.status = "ready"
    asset.error_message = None
    asset.qc_json = json.dumps({"mock": result.mock}, ensure_ascii=False)
    if asset.character_id:
        character = db.get(RoleInstance, asset.character_id)
        if character is not None and character.owner_id == asset.user_id:
            character.voice_asset_id = asset.id
    db.flush()
    return asset
