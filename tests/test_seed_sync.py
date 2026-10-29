from app import db


def test_seed_sync_preserves_ids_references_and_custom_foods(tmp_path, monkeypatch):
    monkeypatch.setattr(db, "DB_PATH", tmp_path / "test.db")
    conn = db.connect()
    conn.executescript(db.SCHEMA)
    with conn:
        conn.execute("""INSERT INTO foods
            (id, name, category, kcal100, protein100, fat100, carb100, source, verified)
            VALUES (42, '魔芋面', '旧分类', 10, 0, 0, 0, 'old', 1)""")
        conn.execute("""INSERT INTO foods
            (name, category, kcal100, protein100, fat100, carb100, source)
            VALUES ('自定义食物', '自定义', 1, 0, 0, 0, 'manual')""")
        conn.execute("INSERT INTO meals (id, eaten_at) VALUES (1, '2026-01-01')")
        conn.execute("""INSERT INTO items
            (meal_id, food_id, name_raw, name_norm, grams, kcal, protein, fat, carb)
            VALUES (1, 42, '魔芋面', '魔芋面', 100, 10, 0, 0, 0)""")
    conn.close()

    db.init_db()
    conn = db.connect()
    assert tuple(conn.execute("SELECT id, kcal100, verified FROM foods WHERE name='魔芋面'").fetchone()) == (42, 20, 1)
    assert conn.execute("SELECT food_id FROM items").fetchone()[0] == 42
    assert not conn.execute("PRAGMA foreign_key_check").fetchall()
    assert conn.execute("SELECT 1 FROM foods WHERE name='自定义食物'").fetchone()
    assert conn.execute("SELECT 1 FROM foods WHERE name='牛排'").fetchone()
    count = conn.execute("SELECT COUNT(*) FROM foods").fetchone()[0]
    conn.close()
    db.init_db()
    conn = db.connect()
    assert conn.execute("SELECT COUNT(*) FROM foods").fetchone()[0] == count
    conn.close()
