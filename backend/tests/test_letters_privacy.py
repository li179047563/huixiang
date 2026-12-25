import uuid
from fastapi.testclient import TestClient
from app.main import app
client = TestClient(app)

def test_letter_and_privacy_export():
    r = client.post("/api/auth/wechat-login", json={"code": f"letter-{uuid.uuid4()}"})
    h = {"Authorization": f"Bearer {r.json()['token']}"}
    c = client.post("/api/characters", headers=h, json={
        "name": "妈妈", "call_me": "小宝", "description_mode": "simple",
        "simple_description": "温和爱操心"}).json()
    letter = client.post("/api/letters", headers=h, json={
        "character_id": c["id"], "content": "妈，我换了新工作，想第一时间告诉你。"})
    assert letter.status_code == 201 and letter.json()["reply"]
    exported = client.get("/api/privacy/export", headers=h)
    assert exported.status_code == 200
    assert exported.json()["characters"][0]["name"] == "妈妈"
    assert exported.json()["letters"]
