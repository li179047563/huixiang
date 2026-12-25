import uuid
import os
os.environ["DATABASE_URL"] = "sqlite:///./test.db"
from fastapi.testclient import TestClient
from app.main import app

client = TestClient(app)

def _login():
    r = client.post("/api/auth/wechat-login", json={"code": f"test-code-{uuid.uuid4()}", "nickname": "li"})
    assert r.status_code == 200, r.text
    return {"Authorization": f"Bearer {r.json()['token']}"}

def test_login_and_create_character_simple():
    h = _login()
    r = client.post("/api/characters", headers=h, json={
        "name": "妈妈", "relation": "母亲", "call_me": "小宝",
        "description_mode": "simple", "simple_description": "温和爱操心，做了一辈子小学老师。"})
    assert r.status_code == 201, r.text
    assert r.json()["accompanied_days"] == 0
    rows = client.get("/api/characters", headers=h).json()
    assert len(rows) == 1 and rows[0]["call_me"] == "小宝"

def test_create_character_detailed_and_update():
    h = _login()
    r = client.post("/api/characters", headers=h, json={
        "name": "爷爷", "description_mode": "detailed",
        "life_timeline": "1940年生于苏州", "personality": "爽朗，口头禅是慢慢来"})
    assert r.status_code == 201, r.text
    cid = r.json()["id"]
    r2 = client.put(f"/api/characters/{cid}", headers=h, json={
        "name": "爷爷", "call_me": "孙子", "description_mode": "detailed",
        "life_timeline": "1940年生于苏州", "personality": "爽朗"})
    assert r2.status_code == 200 and r2.json()["call_me"] == "孙子"

def test_simple_requires_description():
    h = _login()
    r = client.post("/api/characters", headers=h, json={"name": "妈妈", "description_mode": "simple"})
    assert r.status_code == 422

def test_unauthorized():
    assert client.get("/api/characters").status_code == 401
