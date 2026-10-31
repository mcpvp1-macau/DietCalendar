"""数据库初始化与食物种子数据检查。"""

import csv
from collections import Counter
from pathlib import Path

from app import db


ALCOHOL = {"啤酒", "红葡萄酒", "白葡萄酒", "白酒"}
CATEGORIES = {
    "主食/谷物": 87, "蛋白类": 69, "蔬菜": 50, "水果": 35,
    "乳制品/豆奶": 25, "中餐菜品": 187, "饮品/零食": 70, "油/调味": 122, "西式简餐": 10,
}


def test_init_and_seed(tmp_path, monkeypatch):
    """临时数据库创建完整结构，重复初始化不会重复导入。"""
    monkeypatch.setattr(db, "DB_PATH", tmp_path / "dietcal.db")
    db.init_db()
    db.init_db()
    conn = db.connect()
    try:
        tables = {row[0] for row in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        assert {"foods", "meals", "items", "aliases", "targets", "settings", "pantry"} <= tables
        assert conn.execute("PRAGMA user_version").fetchone()[0] == 13
        assert "last_sample_at" in {row[1] for row in conn.execute("PRAGMA table_info(daily_expenditure)")}
        meal_columns = {
            row[1] for row in conn.execute("PRAGMA table_info(meals)")
        }
        assert "deleted_at" in meal_columns
        assert {"manual", "rough"} <= {row[1] for row in conn.execute("PRAGMA table_info(items)")}
        assert conn.execute("PRAGMA foreign_keys").fetchone()[0] == 1
        assert conn.execute("PRAGMA busy_timeout").fetchone()[0] == 5000
        assert conn.execute("PRAGMA journal_mode").fetchone()[0] == "wal"
        foods = conn.execute("SELECT * FROM foods").fetchall()
        assert len(foods) == 655
        assert len({food["name"] for food in foods}) == 655
        assert conn.execute("SELECT fiber100 FROM foods WHERE name='黄咖喱酱'").fetchone()[0] is None
        assert Counter(food["category"] for food in foods) == CATEGORIES
        for food in foods:
            # USDA salsa energy reflects food-specific factors, including fiber.
            if food["name"] not in ALCOHOL and food["name"] != "墨西哥莎莎酱":
                energy = 4 * food["protein100"] + 9 * food["fat100"] + 4 * food["carb100"]
                assert abs(energy - food["kcal100"]) <= 0.15 * food["kcal100"] + 1e-9
    finally:
        conn.close()


def test_seed_csv_format():
    """种子文件的列和单元格满足导入约定。"""
    path = Path(db.__file__).parent / "seed" / "foods.csv"
    with path.open(encoding="utf-8", newline="") as file:
        rows = list(csv.reader(file))
    header, rows = rows[0], rows[1:]
    assert header == ["name", "alias", "category", "kcal100", "protein100", "fat100", "carb100", "fiber100", "default_g", "source"]
    assert len(rows) == 655
    assert all(len(row) == 10 for row in rows)
    names = [row[0] for row in rows]
    assert all(name != "" for name in names)
    assert len(set(names)) == len(names)
    assert all(names.count(name) == 1 for name in ("牛排", "牛肉", "魔芋面", "狭鳕鱼"))
    assert all(row[1] != "0" for row in rows)
    for row in rows:
        for index in (3, 4, 5, 6):
            float(row[index])


def test_v6_database_migrates_expenditure_timestamp_without_data_loss(tmp_path, monkeypatch):
    monkeypatch.setattr(db, "DB_PATH", tmp_path / "v6.db")
    conn = db.connect()
    try:
        conn.execute("""CREATE TABLE daily_expenditure (
            date TEXT PRIMARY KEY, total_kcal REAL NOT NULL, basal_kcal REAL DEFAULT 0,
            active_kcal REAL DEFAULT 0, source TEXT NOT NULL CHECK(source IN ('manual','apple')),
            note TEXT DEFAULT '', updated_at TEXT NOT NULL DEFAULT (datetime('now','localtime'))
        )""")
        conn.execute(
            "INSERT INTO daily_expenditure(date,total_kcal,basal_kcal,active_kcal,source,note) VALUES(?,?,?,?,?,?)",
            ("2026-10-28", 2358, 1800, 558, "apple", "保留"),
        )
        conn.execute("PRAGMA user_version=6")
        conn.commit()
    finally:
        conn.close()

    db.init_db()
    conn = db.connect()
    try:
        columns = {row["name"] for row in conn.execute("PRAGMA table_info(daily_expenditure)")}
        row = conn.execute("SELECT total_kcal, note, last_sample_at FROM daily_expenditure WHERE date='2026-10-28'").fetchone()
        assert {"last_sample_at", "last_sample_full", "sample_count"} <= columns
        assert (row["total_kcal"], row["note"], row["last_sample_at"]) == (2358, "保留", None)
        assert conn.execute("PRAGMA user_version").fetchone()[0] == 13
    finally:
        conn.close()


if __name__ == "__main__":
    import tempfile

    import pytest

    with tempfile.TemporaryDirectory() as directory:
        monkeypatch = pytest.MonkeyPatch()
        try:
            test_init_and_seed(Path(directory), monkeypatch)
        finally:
            monkeypatch.undo()
    test_seed_csv_format()
