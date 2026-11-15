"""餐食时间修改的日期锁定与餐次回归测试。"""

from datetime import datetime

from fastapi.testclient import TestClient

from app import db
from app.config import settings
from app.main import app
from app.routers.meals import _slot_for


def _meal_client(tmp_path, monkeypatch):
    monkeypatch.setattr(db, "DB_PATH", tmp_path / "dietcal.db")
    monkeypatch.setattr(settings, "app_secret", "test-secret")
    monkeypatch.setattr(settings, "passcode", "2580")
    client = TestClient(app)
    client.__enter__()
    client.post("/login", data={"passcode": "2580"})
    conn = db.connect()
    try:
        with conn:
            meal_id = conn.execute(
                "INSERT INTO meals (eaten_at, slot, status) VALUES (?, ?, 'confirmed')",
                ("2026-10-31T12:07:00", "lunch"),
            ).lastrowid
    finally:
        conn.close()
    return client, meal_id


def test_patch_time_preserves_original_date_at_late_and_early_times(tmp_path, monkeypatch):
    client, meal_id = _meal_client(tmp_path, monkeypatch)
    try:
        url = f"/api/meals/{meal_id}"
        original_date = "2026-10-31"

        late = client.patch(url, json={"eaten_at": f"{original_date}T20:15:00"})
        assert late.status_code == 200
        assert late.json()["eaten_at"][:10] == original_date

        early = client.patch(url, json={"eaten_at": f"{original_date}T00:05:00"})
        assert early.status_code == 200
        assert early.json()["eaten_at"][:10] == original_date
    finally:
        client.close()


def test_patch_time_recomputes_slot_from_backend_boundaries(tmp_path, monkeypatch):
    client, meal_id = _meal_client(tmp_path, monkeypatch)
    try:
        url = f"/api/meals/{meal_id}"

        dinner = client.patch(url, json={"eaten_at": "2026-10-31T20:15:00"})
        assert dinner.status_code == 200
        assert dinner.json()["slot"] == "dinner"

        breakfast = client.patch(url, json={"eaten_at": "2026-10-31T09:00:00"})
        assert breakfast.status_code == 200
        assert breakfast.json()["slot"] == "breakfast"
    finally:
        client.close()


def test_slot_for_covers_all_boundary_times():
    expected = {
        "00:00": "snack",
        "04:59": "snack",
        "05:00": "breakfast",
        "10:29": "breakfast",
        "10:30": "lunch",
        "14:59": "lunch",
        "15:00": "dinner",
        "21:29": "dinner",
        "21:30": "snack",
        "23:59": "snack",
    }
    for clock, slot in expected.items():
        when = datetime.strptime(f"2026-11-15T{clock}", "%Y-%m-%dT%H:%M")
        assert _slot_for(when, None) == slot, clock
