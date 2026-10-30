"""日历、统计、食物搜索与 CSV 导出接口测试。"""

import csv
import io

import pytest
from fastapi.testclient import TestClient

from app import db
from app.config import settings
from app.main import app


def _insert_fixture_data() -> None:
    conn = db.connect()
    try:
        with conn:
            conn.execute(
                "INSERT INTO targets (effective_from, kcal, protein_g, carb_g, fat_g) VALUES (?, ?, ?, ?, ?)",
                ("2026-10-29", 2100, 130, 262, 70),
            )
            meals = [
                ("2026-10-27T08:00:00", "breakfast", 1000, 50, "2026/10/27/a_t.jpg"),
                ("2026-10-27T12:00:00", "lunch", 500, 50, None),
                ("2026-10-28T19:00:00", "dinner", 2100, 130, "2026/10/28/c_t.jpg"),
            ]
            for eaten_at, slot, kcal, protein, thumb_key in meals:
                cursor = conn.execute(
                    """INSERT INTO meals (eaten_at, slot, thumb_key, status, est_kcal, est_protein)
                       VALUES (?, ?, ?, 'confirmed', ?, ?)""",
                    (eaten_at, slot, thumb_key, kcal, protein),
                )
                meal_id = cursor.lastrowid
                conn.execute(
                    """INSERT INTO items
                       (meal_id, name_raw, name_norm, grams, kcal, protein, fat, carb, confidence, user_edited)
                       VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                    (meal_id, "鸡胸肉", "鸡胸肉", 100, kcal, protein, 10, 100, 0.9, 0),
                )
    finally:
        conn.close()


def test_calendar_stats_export_and_food_search(tmp_path, monkeypatch):
    """两天有记录、一天无记录时各接口返回完整且正确的结构。"""
    monkeypatch.setattr(db, "DB_PATH", tmp_path / "dietcal.db")
    monkeypatch.setattr(settings, "app_secret", "test-app-secret")
    monkeypatch.setattr(settings, "passcode", "2580")

    with TestClient(app) as client:
        login = client.post("/login", data={"passcode": "2580"}, follow_redirects=False)
        assert login.status_code == 303
        _insert_fixture_data()

        calendar = client.get("/api/calendar?month=2026-10")
        assert calendar.status_code == 200
        calendar_body = calendar.json()
        assert [day["date"] for day in calendar_body["days"]] == ["2026-10-27", "2026-10-28"]
        assert calendar_body["days"][0]["kcal"] == pytest.approx(1500)
        assert calendar_body["days"][0]["count"] == 2
        assert calendar_body["days"][0]["thumb_url"] == "/api/media/2026/10/27/a_t.jpg"
        assert calendar_body["logged_days"] == 2

        stats = client.get("/api/stats?from=2026-10-27&to=2026-10-29")
        assert stats.status_code == 200
        stats_body = stats.json()
        assert stats_body["logged_days"] == 2
        assert stats_body["avg_kcal"] == pytest.approx(1800)
        assert stats_body["on_target_days"] == 1
        assert stats_body["protein_hit_days"] == 1
        assert stats_body["series"][-1] == {"date": "2026-10-29", "kcal": None, "protein": None}

        exported = client.get("/api/export.csv")
        assert exported.status_code == 200
        assert exported.content.startswith(b"\xef\xbb\xbf")
        rows = list(csv.reader(io.StringIO(exported.content.decode("utf-8-sig"))))
        assert len(rows) == 4
        assert rows[0] == [
            "日期", "时间", "餐段", "食物", "克数", "热量kcal", "蛋白g",
            "脂肪g", "碳水g", "识别名", "置信度", "是否手工修改",
        ]

        search = client.get("/api/foods/search", params={"q": "鸡", "limit": 20})
        assert search.status_code == 200
        assert search.json()["items"]
        assert client.get("/api/foods/search", params={"q": ""}).json() == {"items": []}

        created = client.post(
            "/api/foods",
            json={
                "name": "测试酸奶",
                "category": "乳制品/豆奶",
                "kcal100": 60,
                "protein100": 3,
                "fat100": 2,
                "carb100": 8,
            },
        )
        assert created.status_code == 201
        assert client.post(
            "/api/foods",
            json={
                "name": "测试酸奶",
                "category": "乳制品/豆奶",
                "kcal100": 60,
                "protein100": 3,
                "fat100": 2,
                "carb100": 8,
            },
        ).status_code == 409


def test_calendar_expenditure_only_days_are_excluded(tmp_path, monkeypatch):
    """日历只展示有未删除餐食的日期，消耗仅附加到已有日期。"""
    monkeypatch.setattr(db, "DB_PATH", tmp_path / "dietcal.db")
    monkeypatch.setattr(settings, "app_secret", "test-app-secret")
    monkeypatch.setattr(settings, "passcode", "2580")

    with TestClient(app) as client:
        login = client.post("/login", data={"passcode": "2580"}, follow_redirects=False)
        assert login.status_code == 303

        conn = db.connect()
        try:
            with conn:
                conn.executemany(
                    """INSERT INTO meals (eaten_at, slot, status, est_kcal, est_protein)
                       VALUES (?, ?, 'confirmed', ?, ?)""",
                    [
                        ("2026-10-01T08:00:00", "breakfast", 1000, 50),
                        ("2026-10-03T12:00:00", "lunch", 1500, 60),
                    ],
                )
                conn.executemany(
                    """INSERT INTO daily_expenditure
                       (date, total_kcal, source) VALUES (?, ?, 'apple')""",
                    [
                        ("2026-10-02", 2200),
                        ("2026-10-03", 2300),
                    ],
                )
        finally:
            conn.close()

        body = client.get("/api/calendar?month=2026-10").json()

    assert [day["date"] for day in body["days"]] == ["2026-10-01", "2026-10-03"]
    assert body["days"][0]["expenditure"] is None
    assert body["days"][0]["delta"] is None
    assert body["days"][1]["expenditure"] == pytest.approx(2300)
    assert body["days"][1]["delta"] == pytest.approx(1500 - 2300)
    assert body["logged_days"] == 2


if __name__ == "__main__":
    raise SystemExit(pytest.main([__file__]))


def test_day_macros_and_nullable_targets(tmp_path, monkeypatch):
    monkeypatch.setattr(db, 'DB_PATH', tmp_path / 'dietcal.db')
    monkeypatch.setattr(settings, 'app_secret', 'test-app-secret')
    monkeypatch.setattr(settings, 'passcode', '2580')
    with TestClient(app) as client:
        client.post('/login', data={'passcode': '2580'}, follow_redirects=False)
        result = client.put('/api/targets', json={'kcal': 2100, 'protein_g': None, 'carb_g': None, 'fat_g': None, 'deficit_kcal': 500})
        assert result.status_code == 200
        assert [client.get('/api/targets').json()[k] for k in ('protein_g', 'carb_g', 'fat_g')] == [0, 0, 0]
        with db.connect() as conn:
            food = conn.execute('SELECT id, fiber100 FROM foods WHERE fiber100 > 0 LIMIT 1').fetchone()
            for deleted in (None, '2026-10-29'):
                meal = conn.execute("INSERT INTO meals (eaten_at, slot, deleted_at) VALUES ('2026-10-29T12:00:00', 'lunch', ?)", (deleted,)).lastrowid
                conn.execute("INSERT INTO items (meal_id, food_id, name_raw, name_norm, grams, kcal, protein, fat, carb) VALUES (?, ?, 'x', 'x', 150, 100, 10.24, 3.26, 20.35)", (meal, food['id']))
        body = client.get('/api/day/2026-10-29').json()
        assert [body[k] for k in ('protein_g', 'fat_g', 'carb_g', 'fiber_g')] == [10.2, 3.3, 20.4, pytest.approx(food['fiber100'] * 1.5, abs=0.051)]
        assert set(body['targets']) == {'kcal', 'protein_g', 'carb_g', 'fat_g', 'deficit_kcal'}

