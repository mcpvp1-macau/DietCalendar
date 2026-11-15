"""T2 登录、上传与餐次接口冒烟测试。"""

from io import BytesIO
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from PIL import Image

from app import db
from app.config import settings
from app.main import app
from app.services import images, storage, vision


def _test_to_jpeg(src: Path, dst: Path, max_side: int = 1024) -> Path:
    with Image.open(src) as image:
        image = image.convert("RGB")
        image.thumbnail((max_side, max_side))
        image.save(dst, format="JPEG", quality=90)
    return dst


def _test_thumbnail(src: Path, dst: Path, max_side: int = 400) -> Path:
    return _test_to_jpeg(src, dst, max_side=max_side)


def test_login_upload_ready_and_soft_delete(tmp_path, monkeypatch):
    """登录后上传图片，轮询到 ready，最后软删并隐藏餐次。"""
    monkeypatch.setattr(db, "DB_PATH", tmp_path / "dietcal.db")
    monkeypatch.setattr(storage, "DATA_DIR", tmp_path)
    monkeypatch.setattr(settings, "app_secret", "test-app-secret")
    monkeypatch.setattr(settings, "passcode", "2580")
    monkeypatch.setattr(images, "to_jpeg", _test_to_jpeg)
    monkeypatch.setattr(images, "thumbnail", _test_thumbnail)
    monkeypatch.setattr(
        vision,
        "estimate",
        lambda _: {"items": [{"name": "米饭", "grams": 100, "method": "蒸", "confidence": 0.6}]},
    )

    with TestClient(app) as client:
        assert client.get("/api/calendar").status_code == 401
        login = client.post("/login", data={"passcode": "2580"}, follow_redirects=False)
        assert login.status_code == 303
        health = client.get("/healthz")
        assert health.status_code == 200
        assert health.json()["ok"] is True
        assert health.json()["db"] is True

        image = Image.new("RGB", (50, 50), (240, 120, 80))
        buffer = BytesIO()
        image.save(buffer, format="JPEG")
        upload = client.post(
            "/api/meals",
            files={"photo": ("meal.jpg", buffer.getvalue(), "image/jpeg")},
        )
        assert upload.status_code == 200
        created = upload.json()
        assert created["status"] == "pending"

        meal = client.get(f"/api/meals/{created['id']}")
        assert meal.status_code == 200
        body = meal.json()
        assert body["status"] == "ready"
        assert len(body["items"]) == 1
        assert body["items"][0]["grams"] == pytest.approx(100)
        assert body["items"][0]["confidence"] == pytest.approx(0.6)
        assert body["items"][0]["kcal"] == pytest.approx(130, abs=0.01)
        assert body["photo_url"] == "/api/media/" + body["photo_key"].lstrip("/")
        assert body["thumb_url"] == "/api/media/" + body["thumb_key"].lstrip("/")
        assert body["totals"] == body["summary"]
        assert body["items"][0]["name"] == body["items"][0]["name_norm"]
        assert body["items"][0]["matched"] is (body["items"][0]["food_id"] is not None)
        assert client.get("/api/meals").json()[0] == body

        assert client.delete(f"/api/meals/{created['id']}").status_code == 200
        assert client.get(f"/api/meals/{created['id']}").status_code == 404


def test_retry_failed_recognition(tmp_path, monkeypatch):
    monkeypatch.setattr(db, "DB_PATH", tmp_path / "dietcal.db")
    monkeypatch.setattr(storage, "DATA_DIR", tmp_path)
    monkeypatch.setattr(settings, "app_secret", "test-app-secret")
    monkeypatch.setattr(settings, "passcode", "2580")
    monkeypatch.setattr(images, "to_jpeg", _test_to_jpeg)
    monkeypatch.setattr(images, "thumbnail", _test_thumbnail)

    def fail_estimate(_):
        raise vision.VisionError("识别失败")

    monkeypatch.setattr(vision, "estimate", fail_estimate)
    with TestClient(app) as client:
        assert client.post("/api/meals/1/retry").status_code == 401
        client.post("/login", data={"passcode": "2580"}, follow_redirects=False)
        image = Image.new("RGB", (50, 50))
        buffer = BytesIO()
        image.save(buffer, format="JPEG")
        upload = client.post("/api/meals", files={"photo": ("meal.jpg", buffer.getvalue(), "image/jpeg")})
        meal_id = upload.json()["id"]
        assert client.get(f"/api/meals/{meal_id}").json()["status"] == "failed"

        monkeypatch.setattr(vision, "estimate", lambda _: {"items": [{"name": "米饭", "grams": 100}]})
        retry = client.post(f"/api/meals/{meal_id}/retry")
        assert retry.status_code == 202
        assert retry.json() == {"id": meal_id, "status": "pending"}
        assert client.get(f"/api/meals/{meal_id}").json()["status"] == "ready"

        conn = db.connect()
        try:
            with conn:
                conn.execute("UPDATE meals SET status='pending' WHERE id=?", (meal_id,))
            pending = client.post(f"/api/meals/{meal_id}/retry")
            assert pending.status_code == 409
            assert pending.json()["detail"] == "正在识别中"
            with conn:
                conn.execute("UPDATE meals SET photo_key=NULL, status='failed' WHERE id=?", (meal_id,))
            no_photo = client.post(f"/api/meals/{meal_id}/retry")
            assert no_photo.status_code == 409
            assert no_photo.json()["detail"] == "没有原图，无法重试"
        finally:
            conn.close()
        assert client.delete(f"/api/meals/{meal_id}").status_code == 200
        assert client.post(f"/api/meals/{meal_id}/retry").status_code == 404
        assert client.post("/api/meals/999999/retry").status_code == 404


if __name__ == "__main__":
    raise SystemExit(pytest.main([__file__]))


def test_manual_nutrition_and_food_recalculation(tmp_path, monkeypatch):
    monkeypatch.setattr(db, "DB_PATH", tmp_path / "dietcal.db")
    monkeypatch.setattr(settings, "app_secret", "test-app-secret")
    monkeypatch.setattr(settings, "passcode", "2580")
    with TestClient(app) as client:
        client.post("/login", data={"passcode": "2580"})
        conn = db.connect()
        try:
            food = conn.execute("SELECT * FROM foods WHERE name='米饭（熟）'").fetchone()
            with conn:
                meal_id = conn.execute("INSERT INTO meals (eaten_at, slot, status) VALUES ('2026-01-01T12:00:00', 'lunch', 'ready')").lastrowid
        finally:
            conn.close()
        url = f"/api/meals/{meal_id}"
        item = {"food_id": food["id"], "name_raw": "手改米饭", "name_norm": "手改米饭", "grams": 200, "manual": True, "kcal": 333, "protein": 11}
        assert client.patch(url, json={"items": [item]}).status_code == 200
        meal = client.get(url).json()
        assert meal["items"][0]["kcal"] == pytest.approx(food["kcal100"] * 2)
        assert meal["items"][0]["protein"] == pytest.approx(food["protein100"] * 2)
        assert meal["items"][0]["fat"] == pytest.approx(food["fat100"] * 2)
        assert meal["items"][0]["hasPer100"] is True
        assert meal["items"][0]["per100"]["kcal"] == food["kcal100"]
        assert meal["items"][0]["manual"] == 0
        assert meal["items"][0]["food_id"] == food["id"]
        assert meal["est_kcal"] == pytest.approx(food["kcal100"] * 2)
        assert meal["est_kcal_low"] == pytest.approx(food["kcal100"] * 2 * 0.85)
        assert meal["est_kcal_high"] == pytest.approx(food["kcal100"] * 2 * 1.15)
        item["manual"] = False
        assert client.patch(url, json={"items": [item]}).status_code == 200
        meal = client.get(url).json()
        assert meal["items"][0]["manual"] == 0
        assert meal["items"][0]["kcal"] == pytest.approx(food["kcal100"] * 2)
        assert meal["items"][0]["protein"] == pytest.approx(food["protein100"] * 2)


def test_v2_database_migrates_manual_column(tmp_path, monkeypatch):
    monkeypatch.setattr(db, "DB_PATH", tmp_path / "dietcal.db")
    conn = db.connect()
    try:
        # Build a v2 schema even if the current fresh-install schema includes the new column.
        schema = db.SCHEMA.replace(", manual INTEGER DEFAULT 0", "")
        conn.executescript(schema)
        conn.execute("PRAGMA user_version=2")
        conn.commit()
    finally:
        conn.close()
    db.init_db()
    db.init_db()
    conn = db.connect()
    try:
        assert "manual" in {row["name"] for row in conn.execute("PRAGMA table_info(items)")}
        assert conn.execute("PRAGMA user_version").fetchone()[0] == db.SCHEMA_VERSION
    finally:
        conn.close()


def test_pantry_and_unlinked_manual_nutrition(tmp_path, monkeypatch):
    monkeypatch.setattr(db, 'DB_PATH', tmp_path / 'dietcal.db')
    monkeypatch.setattr(settings, 'app_secret', 'test-app-secret')
    monkeypatch.setattr(settings, 'passcode', '2580')
    with TestClient(app) as client:
        client.post('/login', data={'passcode': '2580'})
        conn = db.connect()
        with conn:
            pantry_id = conn.execute("INSERT INTO pantry(name,kcal100,protein100,fat100,carb100) VALUES ('测试',120,10,2,15)").lastrowid
            meal_id = conn.execute("INSERT INTO meals(eaten_at,slot,status,oil_mode) VALUES ('2026-01-01T12:00:00','lunch','ready','off')").lastrowid
        conn.close()
        url = f'/api/meals/{meal_id}'
        items = [dict(pantry_id=pantry_id, name_raw='自定义名称', grams=200, manual=True, kcal=1), dict(name_raw='手填', grams=200, manual=True, kcal=70, protein=3)]
        result = client.patch(url, json={'items': items}).json()['items']
        assert result[0]['hasPer100'] and result[0]['kcal'] == 240 and result[0]['protein'] == 20
        assert result[0]['pantry_id'] == pantry_id and result[0]['name_raw'] == '自定义名称'
        assert result[1]['hasPer100'] is False and result[1]['kcal'] == 70
        assert client.get(url).json()['items'] == result


def test_sourced_override_survives_reload_and_scales(tmp_path, monkeypatch):
    monkeypatch.setattr(db, 'DB_PATH', tmp_path / 'override.db')
    monkeypatch.setattr(settings, 'app_secret', 'test-secret')
    monkeypatch.setattr(settings, 'passcode', '2580')
    with TestClient(app) as client:
        client.post('/login', data={'passcode': '2580'})
        conn = db.connect()
        food = conn.execute("SELECT id FROM foods WHERE name='米饭（熟）'").fetchone()
        with conn:
            meal_id = conn.execute("INSERT INTO meals (eaten_at, slot, status) VALUES ('2026-01-01T12:00:00', 'lunch', 'ready')").lastrowid
        conn.close()
        url = f'/api/meals/{meal_id}'
        item = {'food_id': food['id'], 'name_raw': '米饭', 'grams': 250, 'manual': True,
                'user_edited': 1, 'per100_override': {'kcal': 120, 'protein': 2, 'fat': 1, 'carb': 25}}
        result = client.patch(url, json={'items': [item]}).json()['items'][0]
        assert result['manual'] == 0 and result['hasPer100'] and result['kcal'] == 300
        result = client.get(url).json()['items'][0]
        assert result['per100']['kcal'] == 120 and result['per100_override']['kcal'] == 120
        result['grams'] = 400
        result = client.patch(url, json={'items': [result]}).json()['items'][0]
        assert result['kcal'] == 480 and result['manual'] == 0
        conn = db.connect()
        assert conn.execute('SELECT manual FROM items WHERE meal_id=?', (meal_id,)).fetchone()[0] == 0
        conn.close()
