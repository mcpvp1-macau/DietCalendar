import sqlite3

import pytest
from fastapi.testclient import TestClient

from app import db
from app.config import settings
from app.main import app


@pytest.fixture
def meal_client(tmp_path, monkeypatch):
    monkeypatch.setattr(db, 'DB_PATH', tmp_path / 'test.db')
    monkeypatch.setattr(settings, 'app_secret', 'test-secret')
    monkeypatch.setattr(settings, 'passcode', '2580')
    with TestClient(app) as client:
        client.post('/login', data={'passcode': '2580'})
        conn = db.connect()
        with conn:
            meal_id = conn.execute("INSERT INTO meals (eaten_at, slot, status) VALUES ('2026-01-01T12:00:00', 'lunch', 'ready')").lastrowid
        conn.close()
        yield client, f'/api/meals/{meal_id}'


def test_modes_and_validation(meal_client):
    client, url = meal_client
    food = {'name_raw': '鸡胸', 'grams': 200, 'method': '炒', 'manual': True, 'kcal': 300, 'protein': 40}
    meal = client.patch(url, json={'items': [food]}).json()
    assert meal['items'][0]['matched'] is True
    assert meal['oil_mode'] == 'auto'
    assert next(i for i in meal['items'] if i['is_oil'])['grams'] == 16
    oil = next(i for i in meal['items'] if i['is_oil'])
    assert oil['category'] == '油/调味'
    assert next(i for i in meal['items'] if not i['is_oil'])['category'] == ''
    assert next(i for i in client.get(url).json()['items'] if i['is_oil'])['category'] == '油/调味'
    oil.update(grams=5, kcal=45, protein=0, fat=5, carb=0, manual=True)
    meal = client.patch(url, json={'items': [food, oil], 'oil_mode': 'manual'}).json()
    assert meal['est_kcal'] == 345
    meal['items'][0]['method'] = '蒸'
    meal = client.patch(url, json={'items': meal['items']}).json()
    assert meal['oil_mode'] == 'manual' and meal['est_kcal'] == 345
    assert next(i for i in meal['items'] if i['is_oil'])['grams'] == 5
    meal = client.patch(url, json={'oil_mode': 'off'}).json()
    assert not any(i['is_oil'] for i in meal['items'])
    meal['items'][0]['method'] = '炸'
    meal = client.patch(url, json={'items': meal['items']}).json()
    assert meal['oil_mode'] == 'off' and not any(i['is_oil'] for i in meal['items'])
    meal = client.patch(url, json={'oil_mode': 'auto'}).json()
    assert next(i for i in meal['items'] if i['is_oil'])['grams'] == 30
    assert client.get(url).json()['oil_mode'] == 'auto'
    response = client.patch(url, json={'oil_mode': 'manual', 'items': [food]})
    assert response.status_code == 422 and response.json()['detail'] == 'manual 模式必须包含一条油条目'


def test_manual_oil_and_quick_method(meal_client):
    client, url = meal_client
    conn = db.connect()
    rice_id = conn.execute("SELECT id FROM foods WHERE name='米饭'").fetchone()['id']
    oil_id = conn.execute("SELECT id FROM foods WHERE name='花生油'").fetchone()['id']
    conn.close()
    rice = {'food_id': rice_id, 'name': '米饭', 'grams': 200, 'method': '炒'}
    oil = {'name': '烹调油', 'grams': 5, 'method': '其他', 'manual': True,
           'kcal': 45, 'protein': 0, 'fat': 5, 'carb': 0, 'is_oil': True}
    response = client.patch(url, json={'oil_mode': 'manual', 'items': [rice, oil]})
    assert response.status_code == 200
    meal = response.json()
    assert meal['oil_mode'] == 'manual' and meal['est_kcal'] == pytest.approx(278.4)
    assert next(item for item in meal['items'] if item['is_oil'])['grams'] == 5
    assert next(item for item in meal['items'] if item['is_oil'])['matched'] is True
    rice['method'] = '蒸'
    meal = client.patch(url, json={'items': [rice, oil]}).json()
    assert meal['est_kcal'] == pytest.approx(278.4)
    assert next(item for item in meal['items'] if item['is_oil'])['grams'] == 5
    unmarked = {key: value for key, value in oil.items() if key != 'is_oil'}
    assert client.patch(url, json={'oil_mode': 'manual', 'items': [rice, unmarked]}).status_code == 422
    assert client.patch(url, json={'oil_mode': 'manual', 'items': [rice, {**unmarked, 'food_id': oil_id}]}).json()['items'][1]['is_oil']
    quick = client.post('/api/meals/quick', json={'items': [
        {'food_id': rice_id, 'grams': 200, 'method': '炒'},
        {'name': '油', 'grams': 5, 'kcal': 45, 'protein': 0, 'fat': 5, 'carb': 0, 'is_oil': True},
    ]})
    assert quick.status_code == 200
    items = client.get(f"/api/meals/{quick.json()['id']}").json()['items']
    assert items[0]['method'] == '炒' and items[1]['is_oil']
    assert [item['category'] for item in quick.json()['items']] == ['主食/谷物', '']
    assert [item['category'] for item in items] == ['主食/谷物', '']
    assert all(item['confidence'] == 1 and item['matched'] is True for item in items)


def test_v7_migration(tmp_path, monkeypatch):
    path = tmp_path / 'old.db'
    conn = sqlite3.connect(path)
    old_schema = db.SCHEMA.replace(" oil_mode TEXT NOT NULL DEFAULT 'auto' CHECK(oil_mode IN ('auto','manual','off')),\n", '')
    conn.executescript(old_schema)
    conn.execute("INSERT INTO meals (eaten_at, note) VALUES ('2026-01-01', '保留')")
    conn.execute('PRAGMA user_version=7')
    conn.commit()
    conn.close()
    monkeypatch.setattr(db, 'DB_PATH', path)
    db.init_db()
    conn = db.connect()
    assert conn.execute('PRAGMA user_version').fetchone()[0] == db.SCHEMA_VERSION
    row = conn.execute('SELECT note, oil_mode FROM meals').fetchone()
    assert tuple(row) == ('保留', 'auto')
    conn.close()


def test_seed_oil_added_to_steamed_meal_switches_to_manual(meal_client):
    client, _ = meal_client
    conn = db.connect()
    vegetable = conn.execute("SELECT id FROM foods WHERE name LIKE '%青菜%' LIMIT 1").fetchone()
    if vegetable is None:
        vegetable = conn.execute("SELECT id FROM foods WHERE category LIKE '%蔬菜%' LIMIT 1").fetchone()
    oil_id = conn.execute("SELECT id FROM foods WHERE name='花生油'").fetchone()['id']
    conn.close()
    food = {'food_id': vegetable['id'], 'grams': 100, 'method': '蒸'}
    response = client.post('/api/meals/quick', json={'items': [food]})
    assert response.status_code == 200
    url = f"/api/meals/{response.json()['id']}"
    assert not any(item['is_oil'] for item in client.get(url).json()['items'])
    response = client.patch(url, json={'items': [food, {'food_id': oil_id, 'grams': 10}]})
    assert response.status_code == 200
    meal = client.get(url).json()
    assert meal['oil_mode'] == 'manual'
    assert [(item['food_id'], item['name_norm'], item['grams']) for item in meal['items'] if item['is_oil']] == [(oil_id, '花生油', 10)]


def test_pantry_oil_keeps_its_source_and_nutrients(meal_client):
    client, url = meal_client
    pantry = client.post('/api/pantry', json={'name': '自家菜籽油', 'category': '油/调味', 'kcal100': 900, 'fat100': 100}).json()
    response = client.patch(url, json={'items': [{'pantry_id': pantry['id'], 'name_raw': pantry['name'], 'grams': 10, 'kcal': 90, 'fat': 10, 'is_oil': True}], 'oil_mode': 'manual'})
    assert response.status_code == 200
    meal = client.get(url).json()
    oil = meal['items'][0]
    assert meal['oil_mode'] == 'manual'
    assert (oil['pantry_id'], oil['name_raw'], oil['category'], oil['grams'], oil['kcal']) == (pantry['id'], '自家菜籽油', '油/调味', 10, 90)
    assert oil['hasPer100'] is True
