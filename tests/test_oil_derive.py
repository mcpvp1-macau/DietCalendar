import sqlite3

import pytest
from fastapi.testclient import TestClient

from app import db
from app.config import settings
from app.main import app
from app.services.nutrition import compute_items, derive_oil


@pytest.fixture
def conn():
    connection = sqlite3.connect(':memory:')
    connection.row_factory = sqlite3.Row
    connection.executescript(db.SCHEMA)
    db.load_seed_foods(connection)
    yield connection
    connection.close()


@pytest.mark.parametrize('method,grams', [('炒', 16), ('炸', 30), ('蒸', None)])
def test_recognition_oil(conn, method, grams):
    result = compute_items(conn, [{'name': '鸡胸', 'grams': 200, 'method': method, 'confidence': 1}])
    oils = [item for item in result['items'] if item['is_oil']]
    if grams is None:
        assert not oils
    else:
        assert len(oils) == 1 and oils[0]['grams'] == pytest.approx(grams)
        assert oils[0]['kcal'] == pytest.approx(145 if method == '炒' else 270)
        assert result['kcal_total'] == pytest.approx(result['items'][0]['kcal'] + oils[0]['kcal'])


def test_rough_suppresses_oil(conn):
    assert not any(i.get('is_oil') for i in derive_oil(conn, [{'grams': 200, 'method': '炒', 'rough': True}]))


def test_patch_rederives_oil_and_preserves_manual(tmp_path, monkeypatch):
    monkeypatch.setattr(db, 'DB_PATH', tmp_path / 'test.db')
    monkeypatch.setattr(settings, 'app_secret', 'test-secret')
    monkeypatch.setattr(settings, 'passcode', '2580')
    with TestClient(app) as client:
        client.post('/login', data={'passcode': '2580'})
        conn = db.connect()
        with conn:
            meal_id = conn.execute("INSERT INTO meals (eaten_at, slot, status) VALUES ('2026-01-01T12:00:00', 'lunch', 'ready')").lastrowid
        conn.close()
        url = f'/api/meals/{meal_id}'
        food = {'name_raw': '鸡胸', 'grams': 200, 'method': '炒', 'manual': True, 'kcal': 300, 'protein': 40}
        fake = {'name_raw': '假油', 'grams': 999, 'is_oil': True, 'manual': True, 'kcal': 9999}
        response = client.patch(url, json={'items': [food, fake]})
        assert response.status_code == 200
        meal = response.json()
        oils = [i for i in meal['items'] if i['is_oil']]
        assert len(oils) == 1 and oils[0]['grams'] == pytest.approx(999)
        assert meal['oil_mode'] == 'manual'
        assert meal['items'][0]['kcal'] == 300
        assert meal['est_kcal'] == pytest.approx(10299)
        meal['items'][0]['method'] = '蒸'
        response = client.patch(url, json={'items': meal['items']})
        assert response.status_code == 200
        steamed = response.json()
        assert next(i for i in steamed['items'] if i['is_oil'])['grams'] == 999
        assert steamed['est_kcal'] == meal['est_kcal']


def test_rough_items_do_not_suppress_oil_for_other_foods(conn):
    result = derive_oil(conn, [
        {'grams': 100, 'method': '炒', 'food_id': 1},
        {'grams': 200, 'method': '炒', 'rough': True},
        {'grams': 50, 'method': '炸', 'rough': True},
    ])
    assert [item['grams'] for item in result if item.get('is_oil')] == [8]
    assert not any(item.get('is_oil') for item in derive_oil(conn, [
        {'grams': 100, 'method': '炒', 'rough': True},
        {'grams': 200, 'method': '炸', 'rough': True},
    ]))
