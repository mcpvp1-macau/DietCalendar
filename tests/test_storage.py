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
    with pytest.raises(Exception):
        storage.save_upload(data, datetime(2026, 1, 1))
    original, = tmp_path.glob("photos/**/*_orig.jpg")
    assert original.read_bytes() == data


def test_vlm_is_deterministic_and_specified(tmp_path, monkeypatch):
    from PIL import JpegImagePlugin
    import hashlib
    monkeypatch.setattr(storage, "DATA_DIR", tmp_path)
    source = BytesIO()
    exif = Image.Exif(); exif[270] = "private"
    Image.new("RGB", (3000, 1500), (120, 90, 60)).save(source, "JPEG", exif=exif)
    expected = tmp_path / 'expected.jpg'
    storage.encode_vlm(source.getvalue(), expected, 2048, 92)
    hashes = []
    for _ in range(3):
        key, _ = storage.save_upload(source.getvalue(), datetime(2026, 1, 1))
        path = storage.vlm_path(key)
        assert storage.view_key(key).endswith('_orig.jpg')
        assert {p.name for p in path.parent.glob(path.name.removesuffix('_vlm.jpg') + '*')} == {
            path.name.removesuffix('_vlm.jpg') + suffix for suffix in ('.jpg', '_t.jpg', '_vlm.jpg', '_orig.jpg')
        }
        hashes.append(hashlib.md5(path.read_bytes()).hexdigest())
        assert path.read_bytes() == expected.read_bytes()
        with Image.open(path) as image:
            assert image.size == (2048, 1024)
            assert image.mode == 'RGB' and not image.getexif() and not image.info.get('icc_profile')
            assert JpegImagePlugin.get_sampling(image) == 0
            reference = BytesIO(); Image.new('RGB', (8, 8)).save(reference, 'JPEG', quality=92, subsampling=0)
            with Image.open(reference) as ref: assert image.quantization == ref.quantization
        storage.raw_path(key).unlink(missing_ok=True)
    assert len(set(hashes)) == 1


def test_vlm_uses_upload_not_display(tmp_path, monkeypatch):
    monkeypatch.setattr(storage, "DATA_DIR", tmp_path)
    monkeypatch.setattr(storage.images, "to_jpeg", lambda src, dst, **kw: Image.new("RGB", (32, 32), "red").save(dst))
    monkeypatch.setattr(storage.images, "thumbnail", lambda src, dst, **kw: Image.new("RGB", (8, 8), "red").save(dst))
    source = BytesIO()
    Image.new("RGB", (32, 32), "blue").save(source, "PNG")
    key, _ = storage.save_upload(source.getvalue(), datetime(2026, 1, 1))
    with Image.open(storage.vlm_path(key)) as image:
        assert image.getpixel((0, 0))[2] > 200
    storage.raw_path(key).unlink(missing_ok=True)


def test_legacy_vlm_uses_archive_not_display(tmp_path, monkeypatch):
    monkeypatch.setattr(storage, "DATA_DIR", tmp_path)
    key = "2026/01/01/legacy.jpg"
    display = storage.photo_path(key)
    display.parent.mkdir(parents=True)
    Image.new("RGB", (32, 32), "red").save(display)
    with pytest.raises(storage.StorageError, match="缺少原始上传"):
        storage.vlm_path(key)
    archive = display.with_name("legacy_orig.jpg")
    Image.new("RGB", (32, 32), "blue").save(archive)
    with Image.open(storage.vlm_path(key)) as result:
        assert result.getpixel((0, 0))[2] > 200
