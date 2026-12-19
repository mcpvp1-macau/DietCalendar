"""登录、简单口令与退出登录测试。"""

import pytest
from fastapi.testclient import TestClient

from app.auth import clear_failures
from app.config import settings
from app.main import app


@pytest.fixture()
def client(monkeypatch):
    monkeypatch.setattr(settings, "app_secret", "test-app-secret")
    # 2580 是测试用夹具值，非真实口令。
    monkeypatch.setattr(settings, "passcode", "2580")
    clear_failures("testclient")
    with TestClient(app) as test_client:
        yield test_client
    clear_failures("testclient")


def test_login_accepts_correct_passcode_and_rejects_invalid_values(client):
    success = client.post("/login", data={"passcode": "2580"}, follow_redirects=False)
    assert success.status_code == 303
    assert "dc_session=" in success.headers["set-cookie"]

    assert client.post("/login", data={"passcode": "0000"}).status_code == 401
    assert client.post("/login", data={"passcode": "123"}).status_code == 401
    assert client.post("/login", data={"passcode": "１２３４"}).status_code == 401
    assert client.post("/login", data={"passcode": "1234567890123"}).status_code == 401


def test_five_failures_lock_source_and_correct_code_stays_locked(client):
    for _ in range(5):
        assert client.post("/login", data={"passcode": "0000"}).status_code == 401

    sixth = client.post("/login", data={"passcode": "0000"})
    assert sixth.status_code == 429
    assert sixth.text.find("尝试过多，请稍后再试") >= 0
    assert client.post("/login", data={"passcode": "2580"}).status_code == 429


def test_logout_clears_cookie(client):
    login = client.post("/login", data={"passcode": "2580"}, follow_redirects=False)
    assert login.status_code == 303

    logout = client.post("/logout", follow_redirects=False)
    assert logout.status_code == 303
    assert logout.headers["location"] == "/login"
    assert client.get("/api/calendar").status_code == 401
