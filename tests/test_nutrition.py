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
        assert result['kcal_food'] == 235 and result['kcal_total'] == 235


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
        result = compute_items(conn, [item('米饭', 180), item('不存在的神秘食材xyz', 100)])
        assert result['items'][1]['matched'] is False and result['items'][1]['food_id'] is None
        assert result['items'][1]['kcal'] > 0 and result['items'][1]['rough']
        assert result['kcal_low'] == result['kcal_total'] * 0.7
        assert result['kcal_high'] == result['kcal_total'] * 1.35


def test_round5():
    assert round5(112.5) == 115 and round5(112.49) == 110
    assert round5(-112.5) == -115 and round5(0) == 0


def test_matching():
    with connection() as conn:
        assert normalize_name(' ＡＢＣ（熟） , 米饭 ') == 'abc米饭'
        row, confidence, how, state = match_food(conn, '白饭')
        assert row['name'] == '米饭（熟）' and confidence == 1 and how == 'alias'
        conn.execute('INSERT INTO aliases (raw_name, food_id) VALUES (?, ?)', ('自定义饭', row['id']))
        assert match_food(conn, '自定义饭')[2] == 'alias'
        assert match_food(conn, '米饭饭')[0]['name'] == '米饭（熟）'
        assert match_food(conn, '米饭饭')[2] == 'substring'


if __name__ == '__main__':
    tests = [test_rice, test_chicken, test_stir_oil, test_fried_oil_cap,
             test_unmatched_range, test_round5, test_matching]
    for test in tests:
        test()
    print('nutrition: {} tests passed'.format(len(tests)))


def test_state_and_variant_matching():
    with connection() as conn:
        for query, expected, kcal, state in [
            ('面条（生）', '面条（生）', 333.5, 'raw'),
            ('熟面条', '面条（熟）', 122.3, 'cooked'),
            ('鸡胸肉', '鸡胸肉（熟）', None, 'cooked'),
            ('鸡胸肉（生）', '鸡胸肉（生）', 110, 'raw'),
            ('鸡腿肉', '鸡腿肉（熟）', 209, 'cooked'),
            ('鸡腿肉（生）', '鸡腿肉（生）', 144, 'raw'),
            ('鸭胸肉', '鸭胸肉（熟）', 190, 'cooked'),
            ('鸭胸肉（生）', '鸭胸肉（生）', 130, 'raw'),
            ('三文鱼', '三文鱼（熟）', 206, 'cooked'),
            ('三文鱼（生）', '三文鱼（生）', 197, 'raw'),
            ('小麦粉（高筋，生）', '小麦粉（高筋，生）', 362, 'raw'),
            ('小麦粉（中筋，生）', '小麦粉（中筋，生）', 359, 'raw'),
            ('黑豆（干）', '黑豆（干）', 401, 'raw'),
            ('黑豆（熟）', '黑豆（熟）', 160.4, 'cooked'),
            ('奶粉', '奶粉（全脂）', None, 'unknown'),
            ('脱脂奶粉', '奶粉（脱脂）', None, 'unknown'),
            ('白饭', '米饭（熟）', 130, 'cooked'),
            ('番茄炒蛋', '番茄炒蛋', None, 'unknown'),
            ('可乐', '可乐', None, 'unknown'),
            ('无花果干', '无花果（干）', 249, 'raw'),
            ('蔓越莓干', '蔓越莓（干）', 308, 'raw'),
            ('芭乐', '番石榴（生）', 68, 'raw'),
        ]:
            row, confidence, how, actual_state = match_food(conn, query)
            assert row['name'] == expected
            assert confidence > 0 and how in {'name', 'alias'}
            assert actual_state == state
            if kcal is not None:
                assert row['kcal100'] == kcal


def test_all_normalized_collisions_are_deterministic():
    with connection() as conn:
        groups = {}
        for row in conn.execute('SELECT * FROM foods ORDER BY id'):
            groups.setdefault(normalize_name(row['name']), []).append(row)
        collisions = [rows for rows in groups.values() if len(rows) > 1]
        assert len(collisions) == 100  # 油浸与水浸金枪鱼罐头归一化后同名
        for rows in collisions:
            for row in rows:
                result = match_food(conn, row['name'])
                assert result[0]['id'] in {candidate['id'] for candidate in rows}
                assert match_food(conn, row['name'])[0]['id'] == result[0]['id']


def test_dish_matching_regressions():
    with connection() as conn:
        for query, allowed in [('鸡丝凉面', {'鸡丝凉面', '凉面'}),
                               ('小炒黄牛肉', {'小炒黄牛肉'})]:
            row, _, _, _ = match_food(conn, query)
            assert row is not None and row['name'] in allowed
        assert match_food(conn, '烧烤羊肉串')[0]['name'] == '烤羊肉串'


def test_form_guard_and_bigram_minimum():
    conn = sqlite3.connect(':memory:')
    conn.row_factory = sqlite3.Row
    conn.execute('CREATE TABLE foods (id INTEGER PRIMARY KEY, name TEXT, alias TEXT, retired INTEGER NOT NULL DEFAULT 0)')
    conn.execute('CREATE TABLE aliases (id INTEGER PRIMARY KEY, raw_name TEXT, food_id INTEGER)')
    conn.executemany('INSERT INTO foods (name, alias) VALUES (?, ?)', [('鱼香鸡丝', ''), ('牛肉饭', '')])
    assert match_food(conn, '鸡丝凉面')[2] not in {'substring', 'bigram'}
    assert match_food(conn, '牛肉汤')[2] not in {'substring', 'bigram'}
    conn.execute("INSERT INTO foods (name, alias) VALUES ('宫保鸡丁', '')")
    assert match_food(conn, '宫保鸡肉')[2] == 'bigram'
    assert match_food(conn, '宫保牛肉')[2] != 'bigram'
    conn.close()
