import sqlite3

import pytest
from fastapi.testclient import TestClient

from app import db
from app.config import settings
from app.main import app
from app.services import nutrition, rough


@pytest.mark.parametrize("name,category", [
    ("炸鸡", "油炸"), ("蛋糕", "甜点"), ("番茄蛋汤", "汤粥"),
    ("炒饭", "主食"), ("鸡胸", "禽肉"), ("猪肉", "畜肉"),
    ("清蒸鲈鱼", "水产"), ("鸡蛋", "禽肉"), ("蛋", "蛋类"),
    ("牛奶", "畜肉"), ("酸奶", "乳制品"), ("豆腐", "豆制品"),
    ("菠菜", "蔬菜"), ("苹果", "水果"), ("可乐", "饮品"),
    ("神秘料理", "混合菜品"),
])
def test_classify(name, category):
    assert rough.classify(name) == category


def test_fried_and_factors():
    result = rough.estimate("炸鸡", 200, "炸")
    assert (result["kcal"], result["protein"], result["fat"], result["factor"]) == (640, 28, 40, 1)
    assert rough.estimate("炒饭", 100, "炒")["factor"] == 1.05
    assert rough.estimate("神秘料理", 100, "炒")["factor"] == 1.15


def test_oil_and_range():
    conn = sqlite3.connect(":memory:")
    conn.row_factory = sqlite3.Row
    conn.executescript(db.SCHEMA)
    db.load_seed_foods(conn)
    try:
        matched = {"name": "米饭", "grams": 100, "method": "炒", "confidence": 0.9}
        unknown = {"name": "神秘料理xyz", "grams": 200, "method": "炒"}
        result = nutrition.compute_items(conn, [matched, unknown])
        assert result["items"][1]["rough"] and result["items"][1]["confidence"] == 0.3
        assert result["items"][1]["category"] == "混合菜品"
        assert not any(i["is_oil"] for i in result["items"])
        assert result["kcal_low"] == pytest.approx(result["kcal_total"] * 0.7)
        assert result["kcal_high"] == pytest.approx(result["kcal_total"] * 1.35)
        assert any(i["is_oil"] for i in nutrition.compute_items(conn, [matched])["items"])
    finally:
        conn.close()


def test_patch_persists_rough_and_manual_overrides(tmp_path, monkeypatch):
    monkeypatch.setattr(db, "DB_PATH", tmp_path / "test.db")
    monkeypatch.setattr(settings, "app_secret", "test-secret")
    monkeypatch.setattr(settings, "passcode", "2580")
    with TestClient(app) as client:
        client.post("/login", data={"passcode": "2580"})
        conn = db.connect()
        with conn:
            meal_id = conn.execute("INSERT INTO meals (eaten_at, slot, status) VALUES ('2026-01-01T12:00:00', 'lunch', 'ready')").lastrowid
        conn.close()
        url = f"/api/meals/{meal_id}"
        item = {"name_raw": "神秘料理", "grams": 100, "method": "炒", "rough": True,
                "kcal": 205, "protein": 8, "fat": 11.5, "carb": 15, "rough_category": "混合菜品"}
        result = client.patch(url, json={"items": [item]}).json()
        assert result["items"][0]["rough"]
        assert result["items"][0]["rough_category"] == "混合菜品"
        assert result["est_kcal_low"] == pytest.approx(205 * 0.7)
        assert client.get(url).json()["items"][0]["rough"]
        item.update(manual=True, kcal=333)
        result = client.patch(url, json={"items": [item]}).json()
        assert result["items"][0]["manual"] == 1
        assert not result["items"][0]["rough"]
        assert result["items"][0]["rough_category"] is None
        assert result["items"][0]["kcal"] == 333
        assert not client.get(url).json()["items"][0]["rough"]


def test_v3_database_migrates_rough(tmp_path, monkeypatch):
    monkeypatch.setattr(db, "DB_PATH", tmp_path / "old.db")
    conn = db.connect()
    conn.executescript(db.SCHEMA.replace(", rough INTEGER DEFAULT 0", ""))
    conn.execute("PRAGMA user_version=3")
    conn.commit()
    conn.close()
    db.init_db()
    db.init_db()
    conn = db.connect()
    try:
        assert "rough" in {row["name"] for row in conn.execute("PRAGMA table_info(items)")}
        assert conn.execute("PRAGMA user_version").fetchone()[0] == db.SCHEMA_VERSION
    finally:
        conn.close()
