"""食物搜索排序测试。"""

from fastapi.testclient import TestClient

from app import db
from app.config import settings
from app.main import app


def test_food_search_prioritizes_exact_name(tmp_path, monkeypatch):
    """搜索按名称精确、前缀、包含、别名包含的顺序返回。"""
    monkeypatch.setattr(db, "DB_PATH", tmp_path / "dietcal.db")
    monkeypatch.setattr(db, "load_seed_foods", lambda conn: (0, 0, 0, 0))
    monkeypatch.setattr(settings, "app_secret", "test-app-secret")
    monkeypatch.setattr(settings, "passcode", "2580")

    with TestClient(app) as client:
        client.post("/login", data={"passcode": "2580"}, follow_redirects=False)
        conn = db.connect()
        try:
            with conn:
                conn.executemany(
                    """INSERT INTO foods
                       (name, alias, category, kcal100, protein100, fat100, carb100,
                        fiber100, default_g, source, verified)
                       VALUES (?, ?, '测试', 100, 10, 1, 2, 0, 100, 'test', 0)""",
                    [
                        ("牛肉", "",),
                        ("牛肉面", "",),
                        ("咖喱牛肉饭", "",),
                        ("兰州拉面", "牛肉拉面",),
                    ],
                )
        finally:
            conn.close()

        assert [item["name"] for item in client.get("/api/foods/search?q=牛肉").json()["items"]] == [
            "牛肉",
            "牛肉面",
            "咖喱牛肉饭",
            "兰州拉面",
        ]
        assert client.get("/api/foods/search", params={"q": "牛肉面"}).json()["items"][0]["name"] == "牛肉面"
        assert client.get("/api/foods/search", params={"q": ""}).json() == {"items": []}
        assert len(client.get("/api/foods/search", params={"q": "牛肉", "limit": 2}).json()["items"]) == 2
