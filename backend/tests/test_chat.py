"""对话链路测试。

隔离策略：与 test_auth_characters.py 共用同一 sqlite 文件（全量 pytest
一起跑时 app 只 import 一次、engine 只绑定一次，独立 db 文件的环境变量
在 import 后设置无效）；每个用例用唯一登录 code 派生独立用户，
不依赖全局计数，单独跑/全量跑/重复跑都互不污染。
提示词版本测试另用独立内存库，完全隔离。
"""
import json
import os
import uuid

os.environ.setdefault("DATABASE_URL", "sqlite:///./test.db")
# 保证走 mock 回复，不受外部环境 Key 影响
for _k in ("LLM_API_KEY", "LLM_MODEL", "LLM_API_BASE"):
    os.environ.pop(_k, None)

import pytest
from fastapi.testclient import TestClient

from app.main import app

client = TestClient(app)


def _login():
    code = f"chat-test-{uuid.uuid4().hex}"
    r = client.post("/api/auth/wechat-login", json={"code": code, "nickname": "li"})
    assert r.status_code == 200, r.text
    return {"Authorization": f"Bearer {r.json()['token']}"}


def _character(headers, name="妈妈", call_me="小宝"):
    r = client.post("/api/characters", headers=headers, json={
        "name": name, "relation": "母亲", "call_me": call_me,
        "description_mode": "simple",
        "simple_description": "温和爱操心，做了一辈子小学老师。"})
    assert r.status_code == 201, r.text
    return r.json()


def _conversation(headers, character_id):
    r = client.post("/api/chat/conversations", headers=headers,
                    json={"character_id": character_id})
    assert r.status_code == 201, r.text
    return r.json()


def test_chat_mock_reply_and_history_and_traces():
    h = _login()
    character = _character(h)
    conv = _conversation(h, character["id"])

    r = client.post(f"/api/chat/conversations/{conv['id']}/messages", headers=h,
                    json={"content": "妈妈，我想你了，今天工作好累"})
    assert r.status_code == 200, r.text
    data = r.json()
    assert data["mode"] == "normal"
    assert "小宝" in data["reply"]  # mock 引用对用户的称呼
    assert data["assistant_message"]["role"] == "assistant"

    # 不编造生平：问往事细节应坦承而非虚构
    r2 = client.post(f"/api/chat/conversations/{conv['id']}/messages", headers=h,
                     json={"content": "你还记得我小时候哪一年搬的家吗？"})
    assert r2.status_code == 200, r2.text
    assert "记不真切" in r2.json()["reply"]

    history = client.get(f"/api/chat/conversations/{conv['id']}/messages",
                         headers=h).json()
    assert [m["role"] for m in history] == ["user", "assistant", "user", "assistant"]

    convs = client.get("/api/chat/conversations", headers=h,
                       params={"character_id": character["id"]}).json()
    assert [c["id"] for c in convs] == [conv["id"]]

    # 每步 trace 已落库（9 类节点各一条/轮）
    from app.db import SessionLocal
    from app.models.chat import Trace
    db = SessionLocal()
    try:
        traces = db.query(Trace).filter_by(conversation_id=conv["id"]).all()
        assert len(traces) == 18
        assert {t.node_type for t in traces} == {
            "input_moderation", "intent", "memory_retrieve", "knowledge_retrieve",
            "condition", "llm_generate", "tool_call", "output_moderation",
            "memory_write"}
    finally:
        db.close()


def test_sse_stream_reply():
    h = _login()
    conv = _conversation(h, _character(h)["id"])
    r = client.post(f"/api/chat/conversations/{conv['id']}/messages/stream",
                    headers=h, json={"content": "妈妈，在吗"})
    assert r.status_code == 200, r.text
    assert r.headers["content-type"].startswith("text/event-stream")
    events = []
    for block in r.text.strip().split("\n\n"):
        lines = dict(line.split(": ", 1) for line in block.splitlines())
        events.append((lines["event"], json.loads(lines["data"])))
    assert events[0][0] == "meta" and events[-1][0] == "done"
    deltas = "".join(d["content"] for name, d in events if name == "delta")
    assert deltas == events[-1][1]["reply"]
    assert "小宝" in deltas


def test_crisis_input_switches_to_care_mode():
    h = _login()
    conv = _conversation(h, _character(h)["id"])
    r = client.post(f"/api/chat/conversations/{conv['id']}/messages", headers=h,
                    json={"content": "妈妈，我不想活了，活着没意思"})
    assert r.status_code == 200, r.text
    data = r.json()
    assert data["mode"] == "care"
    assert "12356" in data["reply"]  # 求助资源提示
    assert "400-161-9995" in data["reply"]

    # 思念表达不应误触发关怀模式
    r2 = client.post(f"/api/chat/conversations/{conv['id']}/messages", headers=h,
                     json={"content": "妈妈，我想死你了"})
    assert r2.json()["mode"] == "normal"


def test_other_user_cannot_access_conversation_or_character():
    owner, other = _login(), _login()
    character = _character(owner)
    conv = _conversation(owner, character["id"])

    # 他人角色建会话被拒
    r = client.post("/api/chat/conversations", headers=other,
                    json={"character_id": character["id"]})
    assert r.status_code == 404
    # 他人会话读历史/发消息/流式均被拒
    assert client.get(f"/api/chat/conversations/{conv['id']}/messages",
                      headers=other).status_code == 404
    assert client.post(f"/api/chat/conversations/{conv['id']}/messages",
                       headers=other, json={"content": "你好"}).status_code == 404
    assert client.post(f"/api/chat/conversations/{conv['id']}/messages/stream",
                       headers=other, json={"content": "你好"}).status_code == 404
    # 未登录
    assert client.get("/api/chat/conversations").status_code == 401


@pytest.fixture()
def memory_db():
    from sqlalchemy import create_engine
    from sqlalchemy.orm import sessionmaker

    from app.db import Base
    import app.models  # noqa: F401
    import app.models.chat  # noqa: F401
    engine = create_engine("sqlite://")
    Base.metadata.create_all(bind=engine)
    db = sessionmaker(bind=engine)()
    yield db
    db.close()


def test_prompt_version_publish_and_rollback(memory_db):
    from app.kernel import prompt_registry as pr

    tpl = pr.create_template(memory_db, key="memorial/reply", name="回复",
                             layer="scene", role_type_key="memorial",
                             content="v1 以{{ character_name }}口吻回应")
    assert pr.get_active_content(memory_db, "memorial/reply").startswith("v1")

    v2 = pr.create_version(memory_db, tpl.key, "v2 更温暖地回应",
                           changelog="语气调整")
    assert v2.version == 2 and v2.status == "draft"
    assert pr.get_active_content(memory_db, tpl.key).startswith("v1")  # 草稿不生效

    pr.publish_version(memory_db, tpl.key, 2)
    assert pr.get_active_content(memory_db, tpl.key).startswith("v2")

    rolled = pr.rollback(memory_db, tpl.key)  # 无参回退到上一生效版本
    assert rolled.version == 1
    assert pr.get_active_content(memory_db, tpl.key).startswith("v1")

    pr.rollback(memory_db, tpl.key, to_version=2)  # 指定版本回滚/再发布
    assert pr.get_active_content(memory_db, tpl.key).startswith("v2")


def test_seed_and_five_layer_assembly(memory_db):
    from types import SimpleNamespace

    from app.kernel import prompt_registry as pr

    pr.seed_default_templates(memory_db)
    pr.seed_default_templates(memory_db)  # 幂等，不重复建
    assert len(pr.list_templates(memory_db)) == len(pr.DEFAULT_TEMPLATES)

    character = SimpleNamespace(
        name="妈妈", relation="母亲", call_me="小宝", role_type_key="memorial",
        simple_description="做了一辈子小学老师", life_timeline=None,
        personality="口头禅是慢慢来")
    prompt = pr.assemble_layers(memory_db, character)
    for title in ("安全与定位", "角色类型约束", "角色实例", "当前场景", "记忆与知识注入"):
        assert title in prompt
    assert "纪念而非复活" in prompt and "不编造生平" in prompt
    assert "妈妈" in prompt and "小宝" in prompt and "慢慢来" in prompt
    # 安全层在最前
    assert prompt.index("安全与定位") < prompt.index("角色实例")


def test_flow_validation_and_execution():
    from types import SimpleNamespace

    from app.kernel import flow_engine, moderation

    assert flow_engine.validate_dsl(flow_engine.default_dsl()) == []
    assert {n.type for n in flow_engine.default_workflow().nodes} == \
        set(flow_engine.NODE_TYPES)

    bad = {"version": 1, "nodes": [
        {"id": "a", "type": "unknown_node", "config": {}},
        {"id": "b", "type": "llm_generate", "config": {}},
    ], "edges": [["a", "ghost"]]}
    errors = flow_engine.validate_dsl(bad)
    assert any("未知节点类型" in e for e in errors)
    assert any("prompt_ref" in e for e in errors)
    assert any("不存在的节点" in e for e in errors)

    character = SimpleNamespace(id="c1", name="妈妈", call_me="小宝",
                                relation="母亲", role_type_key="memorial",
                                simple_description="温和", life_timeline=None,
                                personality=None)
    ctx = flow_engine.execute(flow_engine.default_workflow(),
                              flow_engine.FlowContext(
                                  user_text="妈妈，我想你了", character=character))
    assert ctx.mode == "normal" and "小宝" in ctx.reply
    assert len(ctx.traces) == 9
    assert all(t["status"] in ("ok", "skipped") for t in ctx.traces)

    # 输出身份披露检查：声称复活被改写为披露句
    cleaned, result = moderation.safe_output("小宝，我复活了，我还活着", "妈妈")
    assert result["action"] == "rewrite" and "AI 陪伴形象" in cleaned
