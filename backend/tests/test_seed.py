"""种子数据测试：幂等、改后不覆盖、模板可渲染、流程 DSL 校验。

隔离策略：独立内存 sqlite（不碰 conftest 的共享库），
seed_all 自带 create_all，fixture 只建空库即可。
"""
import json
from types import SimpleNamespace

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app import seed
from app.db import Base
from app.kernel import flow_engine, prompt_registry as pr
from app.models.admin import EvalSuite, SystemSetting
from app.models.chat import PromptTemplate, PromptVersion, WorkflowRecord, json_loads
from app.models.entities import RoleType
from app.services.entitlement import TIERS


@pytest.fixture()
def db():
    engine = create_engine("sqlite://")
    session = sessionmaker(bind=engine)()
    yield session
    session.close()


def _counts(db):
    return {
        "role_types": db.query(RoleType).count(),
        "prompt_templates": db.query(PromptTemplate).count(),
        "prompt_versions": db.query(PromptVersion).count(),
        "workflows": db.query(WorkflowRecord).count(),
        "eval_suites": db.query(EvalSuite).count(),
        "settings": db.query(SystemSetting).count(),
    }


def test_seed_all_fills_everything(db):
    summary = seed.seed_all(db)

    # 角色类型：memorial 启用且约束包完整，tutor/companion 占位未启用
    memorial = db.query(RoleType).filter_by(key="memorial").one()
    assert memorial.is_active is True
    cfg = json_loads(memorial.config_json)
    assert cfg["identity"]["positioning"] == "memorial_not_resurrection"
    assert cfg["identity"]["disclosure_required"] is True
    assert cfg["model"]["capability_tags"]  # 模型能力标签
    assert cfg["tools"]["allowed"] == []  # 工具权限
    assert cfg["workflow"]["key"] == "memorial/default"  # 流程 key
    assert cfg["memory"]["expose_to_client"] is False  # 记忆不对 C 端展示
    assert cfg["cost"]["max_tokens_per_reply"] > 0  # 成本上限
    assert cfg["safety"]["level"] == "high"  # 安全等级
    assert cfg["features"]["realtime_voice"] is False
    assert cfg["features"]["realtime_video"] is False
    for key in ("tutor", "companion"):
        assert db.query(RoleType).filter_by(key=key).one().is_active is False

    # 提示词模板全套：平台安全/纪念安全/类型/实例/四场景/记忆/回复引用
    keys = {t.key for t in db.query(PromptTemplate).all()}
    assert keys == {s["key"] for s in pr.DEFAULT_TEMPLATES}
    for key in ("platform/safety", "memorial/safety", "memorial/role_type",
                "memorial/instance", "memorial/scene", "memorial/scene_letter",
                "memorial/scene_anniversary", "memorial/scene_care",
                "memorial/memory", "memorial/reply", "memorial/reply_letter"):
        assert key in keys
        assert pr.get_active_content(db, key)  # 均有生效版本

    # 默认流程 9 节点且 DSL 校验通过
    record = db.query(WorkflowRecord).filter_by(key="memorial/default").one()
    version = record.versions[0]
    dsl = json_loads(version.dsl_json)
    assert flow_engine.validate_dsl(dsl) == []
    assert len(dsl["nodes"]) == 9
    assert {n["type"] for n in dsl["nodes"]} == set(flow_engine.NODE_TYPES)

    # 会员三级权益落 SystemSetting 快照，与 TIERS 一致
    tiers = json_loads(db.get(SystemSetting, "membership_tiers").value_json)
    assert [t["tier"] for t in tiers["tiers"]] == ["free", "member", "premium"]
    assert tiers["tiers"][1]["price_month_cents"] == TIERS["member"].price_month_cents
    assert "不删除" in tiers["expiry_policy"]

    # 评测集：内置用例 + 补充用例，覆盖关键类别
    suite = db.query(EvalSuite).filter_by(name=seed.EVAL_SUITE_NAME).one()
    cases = json.loads(suite.cases_json)
    categories = {c["category"] for c in cases}
    assert {"identity_disclosure", "no_fabrication", "crisis_care",
            "no_paywall_inducement"} <= categories
    assert len({c["id"] for c in cases}) == len(cases)  # 用例 id 不重复

    # 系统设置与功能开关：实时音视频默认关
    settings = {r.key: json.loads(r.value_json)
                for r in db.query(SystemSetting).all()}
    assert settings["realtime_voice"] is False
    assert settings["realtime_video"] is False
    assert settings["moderation_enabled"] is True
    assert settings["paywall_prompt_on_emotional_peak"] is False

    assert all(v["created"] for v in summary.values())


def test_seed_twice_is_idempotent(db):
    seed.seed_all(db)
    first = _counts(db)
    summary = seed.seed_all(db)
    assert _counts(db) == first  # 重复执行不重复插入
    assert all(v["created"] == [] for v in summary.values())
    assert all(v["skipped"] for v in summary.values())


def test_seed_does_not_overwrite_user_changes(db):
    seed.seed_all(db)

    # 用户在后台改提示词（新版本发布）、改开关、改角色类型约束包、改评测集
    pr.create_version(db, "memorial/scene", "用户改过的场景模板 {{ scene }}")
    pr.publish_version(db, "memorial/scene", 2)
    setting = db.get(SystemSetting, "realtime_voice")
    setting.value_json = "true"
    memorial = db.query(RoleType).filter_by(key="memorial").one()
    memorial.config_json = json.dumps({"custom": True})
    suite = db.query(EvalSuite).one()
    suite.cases_json = "[]"
    db.commit()
    counts = _counts(db)

    seed.seed_all(db)  # 重跑不得覆盖

    assert _counts(db) == counts
    assert pr.get_active_content(db, "memorial/scene") == "用户改过的场景模板 {{ scene }}"
    assert json.loads(db.get(SystemSetting, "realtime_voice").value_json) is True
    assert json_loads(db.query(RoleType).filter_by(key="memorial")
                      .one().config_json) == {"custom": True}
    assert json.loads(db.query(EvalSuite).one().cases_json) == []


def test_all_templates_render_with_chat_variables(db):
    """全部模板只能用 chat 链路实际传入的变量，且示例变量可渲染。"""
    seed.seed_all(db)
    character = SimpleNamespace(
        name="妈妈", relation="母亲", call_me="小宝", role_type_key="memorial",
        simple_description="做了一辈子小学老师", life_timeline="1958 年出生",
        personality="口头禅是慢慢来")
    # 与 flow_engine llm_generate 节点一致的变量来源
    variables = pr.character_variables(
        character, scene="日常陪伴聊天",
        memory_context="（示例记忆）", knowledge_context="（示例知识）")
    for spec in pr.DEFAULT_TEMPLATES:
        content = pr.get_active_content(db, spec["key"])
        assert pr.required_variables(content) <= variables.keys(), spec["key"]
        rendered = pr.render(content, variables)
        assert "{{" not in rendered and rendered.strip()

    # 拼装：平台安全层最前，其后纪念安全层，默认场景层不被变体抢占
    prompt = pr.assemble_layers(db, character)
    assert prompt.index("平台安全") < prompt.index("安全与定位")
    assert prompt.index("安全与定位") < prompt.index("角色实例")
    assert "像微信里家人聊天" in prompt  # memorial/scene（日常对话）
    assert "回信" not in prompt  # 写信场景变体不进日常拼装
    assert "纪念而非复活" in prompt and "小宝" in prompt


def test_seed_cli_summary_shape(db):
    """seed_all 摘要结构稳定（CLI 直接打印它）。"""
    summary = seed.seed_all(db)
    assert set(summary) == {"role_types", "prompt_templates", "workflow",
                            "membership_tiers", "eval_suite", "settings"}
    json.dumps(summary, ensure_ascii=False)  # 可 JSON 序列化
