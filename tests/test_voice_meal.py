import httpx
import pytest
from fastapi.testclient import TestClient

from app import db
from app.config import settings
from app.main import app
from app.services import voice_meal


def test_voice_sources_and_rough_recalculate(tmp_path, monkeypatch):
    monkeypatch.setattr(db, 'DB_PATH', tmp_path / 'voice.db')
    monkeypatch.setattr(settings, 'app_secret', 'test-secret')
    monkeypatch.setattr(settings, 'passcode', '2580')

    async def transcribe(self, *args, **kwargs):
        return httpx.Response(200, json={'text': '米饭 青菜 未知菜 家里的牛奶'}, request=httpx.Request('POST', 'http://stt'))

    async def parse(text, pantry):
        return {'items': [
            {'name': '米饭', 'grams': 180},
            {'name': '青菜', 'grams': 100},
            {'name': '神秘蔬菜xyz', 'grams': 100},
            {'name': '牛奶', 'grams': 250, 'source': 'pantry', 'pantry_id': 999},
            {'name': '米饭', 'grams': 100, 'source': 'pantry', 'pantry_id': 999},
        ]}

    monkeypatch.setattr(httpx.AsyncClient, 'post', transcribe)
    monkeypatch.setattr(voice_meal, 'parse', parse)
    with TestClient(app) as client:
        client.post('/login', data={'passcode': '2580'})
        conn = db.connect()
        with conn:
            pantry_id = conn.execute("INSERT INTO pantry (name, kcal100, protein100, fat100, carb100) VALUES ('牛奶', 48, 3, 1, 5)").lastrowid
        conn.close()
        response = client.post('/api/meals/voice', files={'audio': ('voice.wav', b'audio', 'audio/wav')})
        assert response.status_code == 200
        result = response.json()
        items = result['items']
        assert items[0]['food_id'] and items[1]['food_id']
        assert items[2]['rough'] and items[2]['rough_category'] == '蔬菜'
        assert items[2]['hasPer100'] and items[2]['per100']['kcal'] == 40
        assert items[3]['pantry_id'] == pantry_id and items[4]['food_id']
        assert all(item['manual'] == 0 for item in items)
        initial = [item['kcal'] for item in items]
        for item in items:
            item['grams'] *= 2
        response = client.patch(f"/api/meals/{result['meal_id']}", json={'items': items})
        assert response.status_code == 200
        assert [item['kcal'] for item in response.json()['items']] == pytest.approx([k * 2 for k in initial])
