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
        assert all(item['confidence'] >= 0.75 for item in items if item['matched'] and not item['rough'])
        assert result['warnings'] == ['储藏库里没有「米饭」']
        initial = [item['kcal'] for item in items]
        for item in items:
            item['grams'] *= 2
        response = client.patch(f"/api/meals/{result['meal_id']}", json={'items': items})
        assert response.status_code == 200
        assert [item['kcal'] for item in response.json()['items']] == pytest.approx([k * 2 for k in initial])


def test_pantry_intent_scopes():
    cases = [
        ('家里有米饭和脱脂牛奶，还吃了青菜一份', [('米饭', 'pantry'), ('脱脂牛奶', 'pantry'), ('青菜', 'seed')]),
        ('我吃了两个鸡蛋，家里的脱脂希腊酸奶一杯', [('鸡蛋', 'seed'), ('脱脂希腊酸奶', 'pantry')]),
        ('储藏库的大虾仁100克米饭一碗', [('大虾仁', 'pantry'), ('米饭', 'seed')]),
        ('储藏库的大虾仁一百克，米饭一碗', [('大虾仁', 'pantry'), ('米饭', 'seed')]),
        ('米饭一碗，家里的脱脂牛奶250毫升，青菜一份', [('米饭', 'seed'), ('脱脂牛奶', 'pantry'), ('青菜', 'seed')]),
    ]
    for text, expected in cases:
        items = [{'name': name, 'source': 'wrong', 'pantry_id': 123} for name, _ in expected]
        voice_meal.apply_pantry_intent(text, items)
        assert [item['source'] for item in items] == [source for _, source in expected]
        assert all('pantry_id' not in item for item in items)


def test_voice_alias_and_compound_penalty(tmp_path, monkeypatch):
    from app.services.food_aliases import match_voice_food
    monkeypatch.setattr(db, 'DB_PATH', tmp_path / 'aliases.db')
    db.init_db()
    conn = db.connect()
    try:
        row, score, _, _ = match_voice_food(conn, '一份青菜')
        assert score >= 0.75 and row['name'] in ('小白菜', '上海青', '油菜')
        assert match_voice_food(conn, '一份神秘食物xyz')[1] < 0.75
    finally:
        conn.close()


def test_normalize_transcript():
    assert voice_meal.normalize_transcript('家裡的脫汁牛奶') == '家里的脱脂牛奶'


def test_compound_discount(monkeypatch):
    from app.services import nutrition
    from app.services.food_aliases import match_voice_food
    def match(conn, query):
        if query == '青菜':
            return {'name': '香菇炒青菜'}, 1.0, 'alias', 'cooked'
        if query == '小白菜':
            return {'name': '小白菜'}, 1.0, 'name', 'raw'
        return None, 0, 'none', 'unknown'
    monkeypatch.setattr(nutrition, 'match_food', match)
    result = match_voice_food(None, '青菜')
    assert result[0]['name'] == '小白菜' and result[1] == 1.0

@pytest.mark.parametrize(('transcript', 'method', 'expected_method', 'oil'), [
    ('青菜一份', '炒', '其他', False),
    ('炒青菜一份', '炒', '炒', True),
    ('油炸鸡排', '炸', '炸', True),
    ('青菜一份', '未知', '其他', False),
])
def test_voice_oil_requires_spoken_method(tmp_path, monkeypatch, transcript, method, expected_method, oil):
    monkeypatch.setattr(db, 'DB_PATH', tmp_path / 'oil.db')
    monkeypatch.setattr(settings, 'app_secret', 'test-secret')
    monkeypatch.setattr(settings, 'passcode', '2580')

    async def transcribe(self, *args, **kwargs):
        return httpx.Response(200, json={'text': transcript}, request=httpx.Request('POST', 'http://stt'))

    async def parse(text, pantry):
        return {'items': [{'name': '青菜', 'grams': 100, 'method': method}]}

    monkeypatch.setattr(httpx.AsyncClient, 'post', transcribe)
    monkeypatch.setattr(voice_meal, 'parse', parse)
    with TestClient(app) as client:
        client.post('/login', data={'passcode': '2580'})
        response = client.post('/api/meals/voice', files={'audio': ('voice.wav', b'audio', 'audio/wav')})
        assert response.status_code == 200
        items = response.json()['items']
        assert items[0]['method'] == expected_method
        assert any(item['is_oil'] for item in items) is oil
        if oil:
            assert items[-1]['grams'] == (15 if method == '炸' else 8)


def test_voice_corrections_and_conditional_modifiers(tmp_path, monkeypatch):
    from app.services.food_aliases import correct_voice_name, normalize_voice_name, match_voice_food
    monkeypatch.setattr(db, 'DB_PATH', tmp_path / 'corrections.db')
    db.init_db()
    conn = db.connect()
    try:
        for raw, expected in [('樱嘴豆', '鹰嘴豆'), ('鷹嘴豆', '鹰嘴豆'), ('营嘴豆', '鹰嘴豆'),
                              ('黄咖哩', '黄咖喱'), ('咖哩', '咖喱'), ('西蓝花', '西兰花')]:
            assert correct_voice_name(raw) == expected
        assert correct_voice_name('樱嘴豆沙拉') == '樱嘴豆沙拉'
        for raw, expected in [('大黄瓜', '黄瓜'), ('三个鸡蛋', '鸡蛋'), ('一碗虾仁', '虾仁')]:
            assert normalize_voice_name(raw, conn) == expected
        assert normalize_voice_name('大神秘食物', conn) == '大神秘食物'
        assert match_voice_food(conn, '樱嘴豆')[1] >= .75
    finally:
        conn.close()


def test_voice_filters_model_noise(tmp_path, monkeypatch):
    monkeypatch.setattr(db, 'DB_PATH', tmp_path / 'filter.db')
    monkeypatch.setattr(settings, 'app_secret', 'test-secret')
    monkeypatch.setattr(settings, 'passcode', '2580')

    async def transcribe(self, *args, **kwargs):
        return httpx.Response(200, json={'text': '加了三个鸡蛋，佐的一点点盐，计算一下'}, request=httpx.Request('POST', 'http://stt'))

    async def parse(text, pantry):
        return {'items': [{'name': name, 'grams': 100} for name in
                          ['三个鸡蛋', '加你的', '佐的', '计算一下', '这个', '那个', '差不多', '还有', '吃了', '喝的', '', '盐', '123', '这是很长很长的识别噪声文字']]}

    monkeypatch.setattr(httpx.AsyncClient, 'post', transcribe)
    monkeypatch.setattr(voice_meal, 'parse', parse)
    with TestClient(app) as client:
        client.post('/login', data={'passcode': '2580'})
        response = client.post('/api/meals/voice', files={'audio': ('voice.wav', b'audio', 'audio/wav')})
        assert response.status_code == 200
        assert [item['name_raw'] for item in response.json()['items']] == ['鸡蛋']
        assert len(response.json()['warnings']) == 1
