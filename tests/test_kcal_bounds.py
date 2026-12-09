import pytest
from fastapi.testclient import TestClient

from app import db
from app.config import settings
from app.main import app
from app.routers.meals import _recalculate
from app.services import nutrition, storage


@pytest.mark.parametrize('items, factors', [
    ([{'manual': 1}], (1, 1)),
    ([{'manual': 1}, {'manual': 0, 'food_id': 1}], (.85, 1.15)),
    ([{'manual': 1, 'food_id': 1}], (.85, 1.15)),
    ([{'manual': 1, 'pantry_id': 1}], (.85, 1.15)),
    ([{'manual': 1, 'name_raw': '__pantry__:1:x'}], (.85, 1.15)),
    ([{'manual': 1, 'rough': 1}], (.7, 1.35)),
    ([{'food_id': 1}], (.85, 1.15)),
    ([], (.85, 1.15)),
])
def test_bounds_rules(items, factors):
    assert nutrition.kcal_bounds(200, items) == pytest.approx((200 * factors[0], 200 * factors[1]))


def test_quick_patch_and_recalculate(tmp_path, monkeypatch):
    monkeypatch.setattr(db, 'DB_PATH', tmp_path / 'dietcal.db')
    monkeypatch.setattr(storage, 'DATA_DIR', tmp_path)
    monkeypatch.setattr(settings, 'app_secret', 'test-secret')
    monkeypatch.setattr(settings, 'passcode', '2580')
    with TestClient(app) as client:
        client.post('/login', data={'passcode': '2580'})
        manual = {'name': '手填', 'grams': 100, 'kcal': 200, 'protein': 10, 'fat': 2, 'carb': 3}
        meal = client.post('/api/meals/quick', json={'items': [manual]}).json()
        assert (meal['est_kcal_low'], meal['est_kcal_high']) == (200, 200)
        patched = client.patch(f"/api/meals/{meal['id']}", json={'note': '确认'}).json()
        assert (patched['est_kcal_low'], patched['est_kcal_high']) == (200, 200)
        conn = db.connect()
        with conn:
            _recalculate(conn, meal['id'])
            assert tuple(conn.execute('select est_kcal_low,est_kcal_high from meals where id=?', (meal['id'],)).fetchone()) == (200, 200)
            conn.execute('update meals set est_kcal=250 where id=?', (meal['id'],))
            before = [tuple(row) for row in conn.execute('select * from items where meal_id=?', (meal['id'],))]
            _recalculate(conn, meal['id'], bounds_only=True)
            assert tuple(conn.execute('select est_kcal,est_kcal_low,est_kcal_high from meals where id=?', (meal['id'],)).fetchone()) == (250, 250, 250)
            assert before == [tuple(row) for row in conn.execute('select * from items where meal_id=?', (meal['id'],))]
        conn.close()


def test_compute_items_uses_same_bounds(tmp_path, monkeypatch):
    monkeypatch.setattr(db, 'DB_PATH', tmp_path / 'dietcal.db')
    db.init_db()
    conn = db.connect()
    for name in ('米饭', '不存在的神秘食材xyz'):
        result = nutrition.compute_items(conn, [{'name': name, 'grams': 100, 'confidence': .2}])
        assert (result['kcal_low'], result['kcal_high']) == pytest.approx(nutrition.kcal_bounds(result['kcal_total'], result['items']))
    conn.close()
