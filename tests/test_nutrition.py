"""营养换算测试，可直接运行。"""

import sqlite3
from app.db import SCHEMA, load_seed_foods
from app.services.nutrition import compute_items, match_food, normalize_name, round5


def connection():
    conn = sqlite3.connect(':memory:')
    conn.row_factory = sqlite3.Row
    conn.executescript(SCHEMA)
    load_seed_foods(conn)
    return conn


def item(name, grams, method='煮', confidence=0.9):
    return {'name': name, 'grams': grams, 'method': method, 'confidence': confidence}


def test_rice():
    with connection() as conn:
        result = compute_items(conn, [item('米饭', 180)])
        assert result['kcal_food'] == 210 and result['kcal_total'] == 210


def test_chicken():
    with connection() as conn:
        result = compute_items(conn, [item('鸡胸', 150)])
        assert result['protein'] == 34.5


def test_stir_oil():
    with connection() as conn:
        result = compute_items(conn, [item('青菜', 100, '炒')])
        oil = result['items'][1]
        assert oil['is_oil'] and oil['name_raw'] == '烹调油(假设)' and oil['grams'] == 8
        assert oil['kcal'] == 70 and result['kcal_total'] == result['kcal_food'] + 70


def test_fried_oil_cap():
    with connection() as conn:
        result = compute_items(conn, [item('鸡胸', 500, '炸'), item('青菜', 500, '煎')])
        assert result['items'][-1]['grams'] == 50


def test_unmatched_range():
    with connection() as conn:
        baseline = compute_items(conn, [item('米饭', 180)])
        result = compute_items(conn, [item('米饭', 180), item('不存在的神秘食材xyz', 100)])
        assert result['items'][1]['matched'] is False and result['items'][1]['food_id'] is None
        assert result['items'][1]['kcal'] == 0
        assert result['kcal_low'] < baseline['kcal_low'] and result['kcal_high'] > baseline['kcal_high']


def test_round5():
    assert round5(112.5) == 115 and round5(112.49) == 110
    assert round5(-112.5) == -115 and round5(0) == 0


def test_matching():
    with connection() as conn:
        assert normalize_name(' ＡＢＣ（熟） , 米饭 ') == 'abc米饭'
        row, confidence, how = match_food(conn, '白饭')
        assert row['name'] == '米饭' and confidence == 1 and how == 'alias'
        conn.execute('INSERT INTO aliases (raw_name, food_id) VALUES (?, ?)', ('自定义饭', row['id']))
        assert match_food(conn, '自定义饭')[2] == 'alias'
        assert match_food(conn, '米饭饭')[2] == 'fuzzy'


if __name__ == '__main__':
    tests = [test_rice, test_chicken, test_stir_oil, test_fried_oil_cap,
             test_unmatched_range, test_round5, test_matching]
    for test in tests:
        test()
    print('nutrition: {} tests passed'.format(len(tests)))
