from io import BytesIO

import pytest
from fastapi.testclient import TestClient
from PIL import Image

from app import db
from app.config import settings
from app.main import app
from app.services import label_ocr, storage, vision


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setattr(db, 'DB_PATH', tmp_path / 'dietcal.db')
    monkeypatch.setattr(storage, 'DATA_DIR', tmp_path)
    monkeypatch.setattr(settings, 'app_secret', 'test-app-secret')
    monkeypatch.setattr(settings, 'passcode', '2580')
    with TestClient(app) as client:
        assert client.get('/api/pantry').status_code == 401
        client.post('/login', data={'passcode': '2580'})
        yield client


def test_crud(client):
    entry = {'name': '牛奶', 'alias': '奶', 'kcal100': 60}
    created = client.post('/api/pantry', json=entry)
    assert created.status_code == 201
    item = created.json()
    assert item['source'] == 'MANUAL' and item['protein100'] == 0
    assert client.post('/api/pantry', json=entry).status_code == 409
    assert client.post('/api/pantry', json={**entry, 'name': '茶', 'source': 'bad'}).status_code == 422
    assert client.get('/api/pantry', params={'q': '奶'}).json()['items'][0]['id'] == item['id']
    url = f"/api/pantry/{item['id']}"
    updated = client.put(url, json={'name': '鲜牛奶', 'protein100': 3}).json()
    assert updated['name'] == '鲜牛奶' and updated['kcal100'] == 60
    assert client.delete(url).status_code == 204
    assert client.get('/api/pantry').json()['items'] == []
    assert client.put(url, json={'name': 'x'}).status_code == 404


@pytest.mark.parametrize('text, expected, confidence', [
    ('每100克\n能量 1234 kJ/100g\n蛋白质 5.6 g\n脂肪 3.2克\n碳水化合物 12.0 g\n膳食纤维 1.2 g', 295, 1),
    ('每100ml\n能量 296 kcal\n蛋白质 5 g', 296, .4),
    ('每份 45g\n能量 180 kcal\n蛋白质 4.5 g', 400, .4),
    ('乱码', 0, 0),
])
def test_parse(text, expected, confidence):
    result = label_ocr.parse_label_text(text)
    assert result['kcal100'] == expected
    assert result['confidence'] == confidence
    if '45g' in text:
        assert result['basis'] == 'per_serving' and result['protein100'] == 10
    if text == '乱码':
        assert '没读到营养成分表，请手动填写' in result['warnings']


def test_serving_without_amount():
    result = label_ocr.parse_label_text('每份\n能量 100 kcal\n蛋白质 3 g')
    assert result['basis'] == 'per100' and result['confidence'] == .2
    assert result['warnings']


def test_quick_and_photo(client, monkeypatch):
    pantry_id = client.post('/api/pantry', json={'name': '奶', 'kcal100': 60, 'protein100': 3}).json()['id']
    response = client.post('/api/meals/quick', json={'eaten_at': '2026-10-29T12:30:00', 'slot': 'lunch', 'items': [{'pantry_id': pantry_id, 'grams': 250}]})
    assert response.status_code == 200
    meal = response.json()
    assert meal['status'] == 'confirmed' and meal['est_kcal'] == 150
    assert meal['items'][0]['user_edited'] == 0
    assert meal['items'][0]['manual'] == 0 and meal['items'][0]['hasPer100']
    monkeypatch.setattr(vision, 'estimate', lambda _: (_ for _ in ()).throw(RuntimeError('must not run')))
    buffer = BytesIO()
    Image.new('RGB', (20, 20)).save(buffer, format='JPEG')
    response = client.post(f"/api/meals/{meal['id']}/photo", files={'photo': ('photo.jpg', buffer.getvalue(), 'image/jpeg')})
    assert response.status_code == 200
    assert response.json()['photo_key'] and response.json()['thumb_key']
    assert response.json()['status'] == meal['status'] and response.json()['est_kcal'] == meal['est_kcal']


def test_label_draft_and_pantry_photo(client, monkeypatch):
    entry = client.post('/api/pantry', json={'name': '茶', 'kcal100': 1}).json()
    buffer = BytesIO()
    Image.new('RGB', (20, 20)).save(buffer, format='JPEG')
    photo = buffer.getvalue()
    monkeypatch.setattr(label_ocr, 'read_label', lambda path: label_ocr.parse_label_text('能量 20 kcal\n蛋白质 1 g'))
    response = client.post('/api/pantry/label', files={'photo': ('label.jpg', photo, 'image/jpeg')})
    assert response.status_code == 200 and response.json()['kcal100'] == 20
    assert '本地 OCR 读数，保存前请核对' in response.json()['warnings']
    assert len(client.get('/api/pantry').json()['items']) == 1
    monkeypatch.setattr(label_ocr, 'read_label', lambda _: pytest.fail('photo must not run OCR'))
    response = client.post(f"/api/pantry/{entry['id']}/photo", files={'photo': ('label.jpg', photo, 'image/jpeg')})
    assert response.status_code == 200 and response.json()['photo_key']


def test_quick_food_and_manual(client):
    conn = db.connect()
    food = conn.execute("SELECT * FROM foods WHERE name='米饭（熟）'").fetchone()
    conn.close()
    response = client.post('/api/meals/quick', json={'items': [
        {'food_id': food['id'], 'grams': 150},
        {'grams': 50, 'kcal': 40, 'protein': 1, 'fat': 2, 'carb': 3},
    ]})
    assert response.status_code == 200
    assert response.json()['est_kcal'] == pytest.approx(food['kcal100'] * 1.5 + 40)


def test_pantry_serving_values(client):
    response = client.post('/api/pantry', json={'name': '份量', 'serving_kcal': 250, 'serving_protein': 5, 'default_g': 50})
    assert response.status_code == 201
    entry = response.json()
    assert entry['kcal100'] == 500.0 and entry['protein100'] == 10
    updated = client.put(f"/api/pantry/{entry['id']}", json={'serving_kcal': 250, 'kcal100': 123.456, 'default_g': 50})
    assert updated.json()['kcal100'] == 123.5
    assert client.post('/api/pantry', json={'name': '优先', 'serving_kcal': 250, 'kcal100': 99, 'default_g': 50}).json()['kcal100'] == 99
    assert client.post('/api/pantry', json={'name': '缺热量'}).status_code == 422


def test_quick_pantry_thumbnails_and_legacy(client):
    photo_entry = client.post('/api/pantry', json={'name': '有图', 'kcal100': 50}).json()
    plain_entry = client.post('/api/pantry', json={'name': '无图', 'kcal100': 50}).json()
    buffer = BytesIO()
    Image.new('RGB', (20, 20)).save(buffer, format='JPEG')
    assert client.post(f"/api/pantry/{photo_entry['id']}/photo", files={'photo': ('food.jpg', buffer.getvalue(), 'image/jpeg')}).status_code == 200
    result = client.post('/api/meals/quick', json={'items': [
        {'pantry_id': photo_entry['id'], 'grams': 100}, {'pantry_id': plain_entry['id'], 'grams': 100},
        {'name': '有图', 'grams': 100, 'kcal': 50, 'protein': 0, 'fat': 0, 'carb': 0},
    ]})
    assert result.status_code == 200
    meal = result.json()
    assert meal['items'][0]['thumb_url'].startswith('/api/media/')
    items = client.get(f"/api/meals/{meal['id']}").json()['items']
    assert items[0]['thumb_url'].startswith('/api/media/')
    assert items[1]['thumb_url'] is None and items[2]['thumb_url'] is None
    updated = client.patch(f"/api/meals/{meal['id']}", json={'items': items})
    assert updated.status_code == 200
    assert updated.json()['items'][0]['thumb_url'].startswith('/api/media/')


def test_pantry_serving_calories_only(client):
    response = client.post('/api/pantry', json={'name': '只填热量', 'serving_kcal': 200, 'default_g': 100})
    assert response.status_code == 201
    item = response.json()
    assert item['kcal100'] == 200
    assert item['protein100'] == item['fat100'] == item['carb100'] == 0
    updated = client.put(f"/api/pantry/{item['id']}", json={'name': '只填热量', 'serving_kcal': 200, 'default_g': 100})
    assert updated.status_code == 200
    assert updated.json()['kcal100'] == 200


def test_quick_inline_custom_food(client):
    response = client.post('/api/meals/quick', json={'items': [
        {'name': '自制咖啡', 'grams': 300, 'kcal': 120, 'protein': 3, 'fat': 4, 'carb': 18},
    ]})
    assert response.status_code == 200
    assert response.json()['est_kcal'] == 120
    assert client.get('/api/pantry', params={'q': '自制咖啡'}).json()['items'] == []


def test_quick_pantry_photo_and_patch_grams(client):
    pantry = client.post('/api/pantry', json={'name': '测试食品', 'kcal100': 120, 'protein100': 4}).json()
    image = BytesIO()
    Image.new('RGB', (20, 20)).save(image, format='JPEG')
    photo = client.post(f"/api/pantry/{pantry['id']}/photo", files={'photo': ('food.jpg', image.getvalue(), 'image/jpeg')}).json()
    response = client.post('/api/meals/quick', json={'items': [{'pantry_id': pantry['id'], 'grams': 50}]})
    assert response.status_code == 200
    url = f"/api/meals/{response.json()['id']}"
    item = client.get(url).json()['items'][0]
    assert item['pantry_id'] == pantry['id']
    assert item['thumb_url'] == '/api/media/' + photo['photo_key']
    assert item['kcal'] == pytest.approx(60)
    item.update(grams=100, kcal=120, protein=4)
    updated = client.patch(url, json={'items': [item]})
    assert updated.status_code == 200
    assert updated.json()['items'][0]['kcal'] == pytest.approx(120)
    assert updated.json()['items'][0]['pantry_id'] == pantry['id']


def test_replace_item_preserves_identity_and_grams(client):
    rice = client.get('/api/foods/search', params={'q': '米饭'}).json()['items'][0]
    oats = next(x for x in client.get('/api/foods/search', params={'q': '燕麦片'}).json()['items'] if x['name'] == '燕麦片（干）')
    pantry = client.post('/api/pantry', json={'name': '测试牛奶', 'kcal100': 60, 'protein100': 3}).json()
    meal = client.post('/api/meals/quick', json={'items': [{'pantry_id': pantry['id'], 'grams': 150}]}).json()
    item_id = meal['items'][0]['id']
    url = f"/api/meals/{meal['id']}/items/{item_id}"
    for source, expected in [({'food_id': rice['id']}, rice), ({'food_id': oats['id']}, oats), ({'pantry_id': pantry['id']}, pantry)]:
        result = client.patch(url, json=source)
        assert result.status_code == 200
        updated = result.json()
        item = next(i for i in updated['items'] if i['id'] == item_id)
        assert item['grams'] == 150
        assert item['kcal'] == pytest.approx(expected['kcal100'] * 1.5)
        assert item['food_id'] == source.get('food_id')
        assert item['pantry_id'] == source.get('pantry_id')
    assert client.patch(url, json={'food_id': oats['id'], 'pantry_id': pantry['id']}).status_code == 422
