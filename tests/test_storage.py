from datetime import datetime
from io import BytesIO

import pytest
from fastapi.testclient import TestClient
from PIL import Image

from app import db
from app.config import settings
from app.main import app
from app.services import storage, vision


@pytest.mark.parametrize("size, expected", [((4000, 3000), (2048, 1536)), ((800, 600), (800, 600))])
def test_upload_archive_size(tmp_path, monkeypatch, size, expected):
    monkeypatch.setattr(db, "DB_PATH", tmp_path / "dietcal.db")
    monkeypatch.setattr(storage, "DATA_DIR", tmp_path)
    monkeypatch.setattr(settings, "app_secret", "test-app-secret")
    monkeypatch.setattr(settings, "passcode", "2580")
    monkeypatch.setattr(vision, "estimate", lambda _: {"items": []})
    data = BytesIO()
    Image.new("RGB", size, (120, 90, 60)).save(data, format="JPEG")
    with TestClient(app) as client:
        client.post("/login", data={"passcode": "2580"}, follow_redirects=False)
        response = client.post("/api/meals", files={"photo": ("meal.jpg", data.getvalue(), "image/jpeg")})
        assert response.status_code == 200
    original, = tmp_path.glob("photos/**/*_orig.jpg")
    with Image.open(original) as image:
        assert image.size == expected
    assert original.stat().st_size < 1_500_000


def test_undecodable_upload_preserves_original(tmp_path, monkeypatch):
    monkeypatch.setattr(storage, "DATA_DIR", tmp_path)
    monkeypatch.setattr(storage.images, "to_jpeg", lambda *args, **kwargs: None)
    monkeypatch.setattr(storage.images, "thumbnail", lambda *args, **kwargs: None)
    data = b"\xff\xd8\xffbroken"
    storage.save_upload(data, datetime(2026, 1, 1))
    original, = tmp_path.glob("photos/**/*_orig.jpg")
    assert original.read_bytes() == data
