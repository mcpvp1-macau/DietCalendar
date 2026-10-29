"""健康检查测试。"""

from fastapi.testclient import TestClient

from app.main import app


def test_healthz() -> None:
    """健康检查应返回 200。"""
    response = TestClient(app).get("/healthz")
    assert response.status_code == 200
