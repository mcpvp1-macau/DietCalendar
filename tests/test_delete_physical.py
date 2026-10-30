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
def isolated(tmp_path, monkeypatch):
    monkeypatch.setattr(db, 'DB_PATH', tmp_path / 'test.db')
    monkeypatch.setattr(storage, 'DATA_DIR', tmp_path)
    monkeypatch.setattr(settings, 'app_secret', 'test-secret')
    monkeypatch.setattr(settings, 'passcode', '2580')
    def convert(src, dst, max_side=1024):
        with Image.open(src) as image:
            image.convert('RGB').save(dst, 'JPEG')
    monkeypatch.setattr(images, 'to_jpeg', convert)
    monkeypatch.setattr(images, 'thumbnail', convert)
    monkeypatch.setattr(vision, 'estimate', lambda _: {'items': [{'name': '米饭', 'grams': 100}]})
    image = BytesIO()
    Image.new('RGB', (20, 20), 'orange').save(image, 'JPEG')
    with TestClient(app) as client:
        client.post('/login', data={'passcode': '2580'})
        yield client, image.getvalue(), tmp_path


def create(isolated):
    client, data, _ = isolated
    result = client.post('/api/meals/batch', data={'roles': json.dumps(['recognize', 'recognize'])},
                         files=[('photos', ('food.jpg', data, 'image/jpeg')) for _ in range(2)])
    assert result.status_code == 201
    return client.get('/api/meals/' + str(result.json()['id'])).json()


def counts(mid):
    conn = db.connect()
    result = tuple(conn.execute(f'SELECT count(*) FROM {table} WHERE {column}=?', (mid,)).fetchone()[0]
                   for table, column in [('meals', 'id'), ('items', 'meal_id'), ('meal_photos', 'meal_id')])
    foreign_keys = conn.execute('PRAGMA foreign_keys').fetchone()[0]
    conn.close()
    return result, foreign_keys


def files(root):
    return sorted(str(p.relative_to(root / 'photos')) for p in (root / 'photos').rglob('*') if p.is_file())


def test_delete_meal_physical(isolated):
    client, _, root = isolated
    meal = create(isolated)
    mid = meal['id']
    before, pragma = counts(mid)
    names = files(root)
    assert before == (1, 2, 2) and pragma == 1 and len(names) == 8
    result = client.delete(f'/api/meals/{mid}')
    assert result.json() == {'deleted': True, 'files_removed': 8, 'files_failed': 0}
    assert counts(mid)[0] == (0, 0, 0) and files(root) == []
    print(f'MEAL before={before} files={len(names)} names={names} after={counts(mid)[0]} files_after={len(files(root))} result={result.json()} foreign_keys={pragma}')
    assert client.delete(f'/api/meals/{mid}').status_code == 404


def test_delete_photo_physical_and_recalculate(isolated):
    client, _, root = isolated
    meal = create(isolated)
    mid = meal['id']
    first, second = meal['photos']
    before = counts(mid)[0]
    before_files = files(root)
    result = client.delete(f"/api/meals/{mid}/photos/{first['id']}")
    assert result.json() == {'deleted': True, 'items_removed': 1, 'files_removed': 4}
    after = client.get(f'/api/meals/{mid}').json()
    assert counts(mid)[0] == (1, 1, 1)
    assert len(files(root)) == 4 and set(files(root)).issubset(before_files)
    assert after['items'][0]['source_photo_id'] == second['id']
    assert after['est_kcal'] == pytest.approx(after['items'][0]['kcal'])
    assert meal['est_kcal'] == pytest.approx(2 * after['est_kcal'])
    print(f"PHOTO before={before} files={len(before_files)} kcal={meal['est_kcal']} after={counts(mid)[0]} files={len(files(root))} kcal={after['est_kcal']}")
    assert client.delete(f"/api/meals/{mid}/photos/{first['id']}").status_code == 404


def test_delete_photo_other_meal_404(isolated):
    client, _, _ = isolated
    one, two = create(isolated), create(isolated)
    assert client.delete(f"/api/meals/{one['id']}/photos/{two['photos'][0]['id']}").status_code == 404
    assert counts(one['id'])[0] == (1, 2, 2) and counts(two['id'])[0] == (1, 2, 2)


def test_delete_rejects_unsafe_keys_and_logs_failures(isolated, monkeypatch, caplog):
    client, _, root = isolated
    meal = create(isolated)
    outside = root / 'outside.jpg'
    outside.write_bytes(b'preserve')
    conn = db.connect()
    with conn:
        conn.execute('UPDATE meal_photos SET photo_key=? WHERE id=?', ('../outside.jpg', meal['photos'][0]['id']))
    conn.close()
    response = client.delete(f"/api/meals/{meal['id']}")
    assert response.status_code == 200 and response.json()['files_failed'] >= 1
    assert outside.read_bytes() == b'preserve'
    assert '不安全' in caplog.text


def test_delete_meal_fallback_when_foreign_keys_disabled(isolated, monkeypatch):
    client, _, _ = isolated
    meal = create(isolated)
    original = db.connect
    def no_foreign_keys():
        conn = original()
        conn.execute('PRAGMA foreign_keys=OFF')
        return conn
    monkeypatch.setattr(db, 'connect', no_foreign_keys)
    assert client.delete(f"/api/meals/{meal['id']}").status_code == 200
    assert counts(meal['id'])[0] == (0, 0, 0)
