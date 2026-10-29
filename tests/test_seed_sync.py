import asyncio

from app import db
from app.routers.foods import search_foods
from app.services.nutrition import match_food


def test_seed_sync_removes_or_retires_missing_foods(tmp_path, monkeypatch, caplog):
    monkeypatch.setattr(db, "DB_PATH", tmp_path / "test.db")
    conn = db.connect()
    conn.executescript(db.SCHEMA)
    with conn:
        conn.execute("""INSERT INTO foods
            (id, name, category, kcal100, protein100, fat100, carb100, source, verified, retired)
            VALUES (42, '魔芋面', '旧分类', 10, 0, 0, 0, 'old', 1, 1)""")
        conn.executemany("""INSERT INTO foods
            (id, name, category, kcal100, protein100, fat100, carb100, source)
            VALUES (?, ?, '旧分类', 1, 0, 0, 0, 'old')""",
            [(43, '无引用遗留食物'), (44, '独特退役食物')])
        conn.execute("INSERT INTO meals (id, eaten_at) VALUES (1, '2026-01-01')")
        conn.executemany("""INSERT INTO items
            (meal_id, food_id, name_raw, name_norm, grams, kcal, protein, fat, carb)
            VALUES (1, ?, '历史食物', '历史食物', 100, 10, 0, 0, 0)""", [(42,), (44,)])
        conn.execute("INSERT INTO aliases (raw_name, food_id) VALUES ('退役别名', 44)")
    conn.close()

    import logging
    with caplog.at_level(logging.INFO, logger="uvicorn.error"):
        db.init_db()
    assert '删除 1 / 退役 1' in caplog.text
    conn = db.connect()
    assert tuple(conn.execute("SELECT id, kcal100, verified, retired FROM foods WHERE name='魔芋面'").fetchone()) == (42, 20, 1, 0)
    assert conn.execute("SELECT 1 FROM foods WHERE id=43").fetchone() is None
    assert tuple(conn.execute("SELECT foods.retired, items.food_id FROM foods JOIN items ON items.food_id=foods.id WHERE foods.id=44").fetchone()) == (1, 44)
    assert not conn.execute("PRAGMA foreign_key_check").fetchall()
    assert conn.execute("SELECT 1 FROM foods WHERE name='牛排' AND retired=0").fetchone()
    assert not asyncio.run(search_foods(q='独特退役食物', limit=20))["items"]
    for name in ('独特退役食物', '退役别名'):
        matched, _, _, _ = match_food(conn, name)
        assert matched is None or matched['id'] != 44
    count = conn.execute("SELECT COUNT(*) FROM foods").fetchone()[0]
    conn.close()
    with caplog.at_level(logging.INFO, logger="uvicorn.error"):
        db.init_db()
    assert '删除 0 / 退役 0' in caplog.text
    conn = db.connect()
    assert conn.execute("SELECT COUNT(*) FROM foods").fetchone()[0] == count
    conn.close()
