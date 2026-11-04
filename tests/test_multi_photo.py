import json
from io import BytesIO

import pytest
from PIL import Image
from fastapi.testclient import TestClient
from app import db
from app.config import settings
from app.main import app
from app.services import images, storage, vision


@pytest.fixture
def setup(tmp_path, monkeypatch):
    monkeypatch.setattr(db, "DB_PATH", tmp_path / "db.sqlite")
    monkeypatch.setattr(storage, "DATA_DIR", tmp_path)
    monkeypatch.setattr(settings, "app_secret", "test-secret")
    monkeypatch.setattr(settings, "passcode", "2580")

    def convert(src, dst, max_side=1024):
        with Image.open(src) as im:
            im.convert("RGB").save(dst, "JPEG")
        return dst

    monkeypatch.setattr(images, "to_jpeg", convert)
    monkeypatch.setattr(images, "thumbnail", convert)
    monkeypatch.setattr(
        vision, "estimate", lambda _: {"items": [{"name": "米饭", "grams": 100, "method": "蒸"}]}
    )
    buf = BytesIO()
    Image.new("RGB", (20, 20)).save(buf, "JPEG")
    with TestClient(app) as client:
        client.post("/login", data={"passcode": "2580"})
        yield client, buf.getvalue(), monkeypatch


def upload(client, data, roles, url="/api/meals/batch"):
    return client.post(
        url,
        data={"roles": json.dumps(roles)},
        files=[("photos", ("food.jpg", data, "image/jpeg")) for _ in roles],
    )


def test_migration_and_repeat(tmp_path, monkeypatch):
    monkeypatch.setattr(db, "DB_PATH", tmp_path / "old.db")
    conn = db.connect()
    conn.executescript(db.SCHEMA)
    for key, deleted, status in [
        ("a.jpg", None, "confirmed"),
        (None, None, "ready"),
        ("b.jpg", "2020", "failed"),
    ]:
        mid = conn.execute(
            "INSERT INTO meals(eaten_at,photo_key,deleted_at,status,est_kcal) VALUES (?,?,?,?,?)",
            ("2020", key, deleted, status, 123),
        ).lastrowid
        conn.execute(
            "INSERT INTO items(meal_id,name_raw,name_norm,grams,kcal,protein,fat,carb) VALUES (?, '米','米',1,2,3,4,5)",
            (mid,),
        )
    conn.execute("PRAGMA user_version=10")
    conn.commit()
    conn.close()
    db.init_db()
    db.init_db()
    conn = db.connect()
    assert conn.execute("PRAGMA user_version").fetchone()[0] == db.SCHEMA_VERSION
    assert [
        tuple(r)
        for r in conn.execute("SELECT role,status,result_count FROM meal_photos ORDER BY meal_id")
    ] == [("recognize", "ready", 1), ("recognize", "failed", 1)]
    assert {"pending_since", "attempts"} <= {r["name"] for r in conn.execute("PRAGMA table_info(meal_photos)")}
    assert all(tuple(r) == (None, 0) for r in conn.execute("SELECT pending_since,attempts FROM meal_photos"))
    assert conn.execute("SELECT count(*),sum(kcal) FROM items").fetchone()[:] == (3, 6)
    assert conn.execute("SELECT sum(est_kcal) FROM meals").fetchone()[0] == 369
    conn.close()


def test_batch_duplicate_edit_delete_and_retry(setup):
    client, data, monkeypatch = setup
    r = upload(client, data, ["recognize", "recognize", "archive"])
    assert r.status_code == 201
    meal_id = r.json()["id"]
    url = f"/api/meals/{meal_id}"
    assert [p["status"] for p in r.json()["photos"]] == ["pending", "pending", "skipped"]
    meal = client.get(url).json()
    photos = meal["photos"]
    assert [p["position"] for p in photos] == [0, 1, 2]
    assert [p["status"] for p in photos] == ["ready", "ready", "skipped"]
    assert [p["winning_variant"] for p in photos[:2]] == ["1024q92", "1024q92"]
    archive_key = photos[2]["photo_url"].removeprefix("/api/media/")
    assert not storage.raw_path(archive_key).exists()
    assert all(i["possible_duplicate"] and i["source_photo_id"] for i in meal["items"])
    item = meal["items"][0]
    expected_kcal = item["per100"]["kcal"] * item["grams"] / 100
    item.update(manual=True, kcal=777)
    meal = client.patch(url, json={"items": meal["items"]}).json()
    assert meal["items"][0]["kcal"] == pytest.approx(expected_kcal)
    client.patch(f"{url}/photos/{photos[0]['id']}", json={"role": "archive"})
    assert client.get(url).json()["items"][0]["kcal"] == pytest.approx(expected_kcal)
    upload(client, data, ["recognize"], url + "/photos")
    meal = client.get(url).json()
    assert meal["items"][0]["kcal"] == pytest.approx(expected_kcal) and len(meal["items"]) == 3
    key = photos[1]["photo_url"].removeprefix("/api/media/")
    assert client.delete(f"{url}/photos/{photos[1]['id']}").json() == {"deleted": True, "items_removed": 1, "files_removed": 4}
    assert client.delete(f"{url}/photos/{photos[1]['id']}").status_code == 404
    assert not storage.photo_path(key).exists() and len(client.get(url).json()["items"]) == 2
    monkeypatch.setattr(vision, "estimate", lambda _: (_ for _ in ()).throw(ValueError("失败")))
    failed = upload(client, data, ["recognize", "archive"], url + "/photos").json()["photos"][-2]
    assert client.get(url).json()["photos"][-2]["status"] == "failed"
    monkeypatch.setattr(vision, "estimate", lambda _: {"items": [{"name": "面条", "grams": 100}]})
    assert client.post(f"{url}/photos/{failed['id']}/retry").status_code == 202
    assert client.get(url).json()["photos"][-2]["status"] == "ready"


def test_limits_and_roles(setup):
    c, data, _ = setup
    r = upload(c, data, ["recognize"] * 5 + ["archive"] * 5)
    mid = r.json()["id"]
    url = f"/api/meals/{mid}"
    assert upload(c, data, ["archive"], url + "/photos").status_code == 409
    assert (
        c.patch(
            f"{url}/photos/{r.json()['photos'][-1]['id']}", json={"role": "recognize"}
        ).status_code
        == 409
    )
    c.delete(f"{url}/photos/{r.json()['photos'][0]['id']}")
    assert upload(c, data, ["recognize", "recognize"], url + "/photos").status_code == 409
    assert upload(c, data, ["recognize"], url + "/photos").status_code == 201


def test_calendar_and_legacy(setup):
    c, data, _ = setup
    old = c.post(
        "/api/meals",
        files={"photo": ("a.jpg", data, "image/jpeg")},
        data={"eaten_at": "2026-04-02T10:00:00"},
    ).json()
    url = f"/api/meals/{old['id']}"
    m = c.get(url).json()
    assert len(m["photos"]) == 1 and m["photos"][0]["role"] == "recognize"
    olditems = m["items"]
    r = c.post(url + "/photo", files={"photo": ("a.jpg", data, "image/jpeg")})
    assert len(olditems) == 1 and r.json()["items"] == [] and r.json()["photos"][0]["role"] == "archive"
    later = upload(c, data, ["archive", "recognize"])
    mid = later.json()["id"]
    c.patch(f"/api/meals/{mid}", json={"eaten_at": "2026-04-02T11:00:00"})
    m = c.get(f"/api/meals/{mid}").json()
    day = c.get("/api/calendar?month=2026-04").json()["days"][0]
    assert day["thumb_url"] == m["photos"][1]["thumb_url"] == m["thumb_url"]
    c.delete(f"/api/meals/{mid}/photos/{m['photos'][1]['id']}")
    assert (
        c.get("/api/calendar?month=2026-04").json()["days"][0]["thumb_url"]
        == m["photos"][0]["thumb_url"]
    )
    c.delete(f"/api/meals/{mid}/photos/{m['photos'][0]['id']}")
    # 当天还有更早那餐的照片：日历要往前找最近一张有图的，而不是清空。
    earlier = c.get(url).json()
    assert c.get("/api/calendar?month=2026-04").json()["days"][0]["thumb_url"] == earlier["thumb_url"]
    # 当天所有照片都删掉之后才为空。
    for photo in earlier["photos"]:
        c.delete(f"{url}/photos/{photo['id']}")
    assert c.get("/api/calendar?month=2026-04").json()["days"][0]["thumb_url"] is None


def test_failure_does_not_stop_other_photo_and_recovery(setup):
    c, data, monkeypatch = setup
    calls = []

    def estimate(_):
        calls.append(1)
        if len(calls) == 1:
            raise ValueError("首图失败")
        return {"items": [{"name": "米饭", "grams": 100}]}

    monkeypatch.setattr(vision, "estimate", estimate)
    result = upload(c, data, ["recognize", "recognize"]).json()
    meal = c.get(f"/api/meals/{result['id']}").json()
    assert [p["status"] for p in meal["photos"]] == ["failed", "ready"]
    assert len(meal["items"]) == 1 and meal["status"] == "ready"
    conn = db.connect()
    with conn:
        conn.execute(
            "UPDATE meal_photos SET status='pending',created_at=datetime('now','localtime','-6 minutes') WHERE id=?",
            (meal["photos"][0]["id"],),
        )
    conn.close()
    from app.routers.meals import recover_interrupted

    recover_interrupted()
    photo = c.get(f"/api/meals/{result['id']}").json()["photos"][0]
    assert photo["status"] == "failed" and photo["error"] == "重启中断，可重试"


def test_watchdog_and_retry(setup):
    from app.routers import meals

    client, data, monkeypatch = setup
    result = upload(client, data, ["recognize", "archive"]).json()
    mid, pid, archive = result["id"], result["photos"][0]["id"], result["photos"][1]["id"]
    url = f"/api/meals/{mid}/photos/{pid}/retry"
    # Keep requeued jobs pending so each watchdog scan can be checked deterministically.
    monkeypatch.setattr(meals, "_process_photo", lambda _: None)
    def update(sql, args=()):
        conn = db.connect()
        with conn:
            conn.execute(sql, args)
        conn.close()
    def expire():
        update("UPDATE meal_photos SET pending_since=datetime('now','localtime','-10 minutes'),processing_at=datetime('now','localtime','-10 minutes') WHERE id=?", (pid,))
    update("UPDATE meal_photos SET status='pending',attempts=0 WHERE id=?", (pid,))
    for attempt in (1, 2):
        expire()
        meals.watchdog_scan()
        photo = client.get(f"/api/meals/{mid}").json()["photos"][0]
        assert photo["status"] == "pending" and photo["attempts"] == attempt
        assert photo["pending_seconds"] < 5
    expire()
    meals.watchdog_scan()
    photo = client.get(f"/api/meals/{mid}").json()["photos"][0]
    assert photo["status"] == "failed" and photo["error"] == "超时未完成，可重试"
    assert photo["pending_seconds"] is None
    assert client.post(url).status_code == 202
    response = client.post(url)
    assert response.status_code == 409 and response.json()["detail"] == "照片正在识别中"
    expire()
    assert client.post(url).status_code == 202
    assert client.get(f"/api/meals/{mid}").json()["photos"][0]["attempts"] == 4
    update("UPDATE meal_photos SET status='ready' WHERE id=?", (pid,))
    response = client.post(url)
    assert response.status_code == 409 and response.json()["detail"] == "这张照片已经识别完成"
    response = client.post(f"/api/meals/{mid}/photos/{archive}/retry")
    assert response.status_code == 409 and response.json()["detail"] == "仅存档的照片不参与识别"


def test_processing_state_and_empty_retry(setup):
    from app.routers import meals
    client, data, monkeypatch = setup
    seen = []
    def estimate(path):
        conn = db.connect()
        row = conn.execute("SELECT * FROM meal_photos WHERE status='pending'").fetchone()
        seen.append((row['processing_at'], path.name, path.parent))
        conn.close()
        return {'items': []} if len(seen) < 3 else {'items': [{'name': '米饭', 'grams': 100}]}
    monkeypatch.setattr(vision, 'estimate', estimate)
    result = upload(client, data, ['recognize']).json()
    photo = client.get(f"/api/meals/{result['id']}").json()['photos'][0]
    assert all(x[0] for x in seen) and seen[0][1].endswith('_vlm.jpg')
    assert [x[1] for x in seen[1:]] == ['1280q92.jpg', '896q95.jpg'] and not seen[1][2].exists()
    assert photo['status'] == 'ready' and photo['processing_at'] is None
    assert photo['winning_variant'] == '896q95'
