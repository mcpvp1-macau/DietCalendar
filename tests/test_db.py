"""数据库初始化与食物种子数据检查。"""

import csv
import unicodedata
from collections import Counter
from contextlib import closing
from pathlib import Path

from app import db
from app.services.nutrition import match_food


ALCOHOL = {"啤酒", "红葡萄酒", "白葡萄酒", "白酒"}
SEED_COUNT = 1286
CATEGORIES = {
    "主食/谷物": 210, "蛋白类": 245, "蔬菜": 147, "水果": 114,
    "乳制品/豆奶": 37, "中餐菜品": 238, "饮品/零食": 86, "油/调味": 133, "西式简餐": 76,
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
        assert conn.execute("PRAGMA user_version").fetchone()[0] == db.SCHEMA_VERSION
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
        assert len(foods) == SEED_COUNT
        assert len({food["name"] for food in foods}) == SEED_COUNT
        assert conn.execute("SELECT fiber100 FROM foods WHERE name='黄咖喱酱'").fetchone()[0] is None
        assert Counter(food["category"] for food in foods) == CATEGORIES
        guava = conn.execute("SELECT * FROM foods WHERE name='番石榴（生）'").fetchone()
        assert guava["alias"] == "番石榴|芭乐|那拔|拔仔|鸡屎果"
        assert tuple(guava[k] for k in ("kcal100", "protein100", "fat100", "carb100", "fiber100", "source")) == (68, 2.55, 0.95, 14.32, 5.4, "USDA")
        for name, alias in (("释迦果", "番荔枝"), ("覆盆子", "树莓"), ("龙贡果", "龙宫果")):
            assert alias in conn.execute("SELECT alias FROM foods WHERE name=?", (name,)).fetchone()[0].split("|")
        for food in foods:
            if food["name"] not in ALCOHOL and (food["fiber100"] or 0) < 5:
                energy = 4 * food["protein100"] + 9 * food["fat100"] + 4 * food["carb100"]
                assert abs(energy - food["kcal100"]) <= 0.12 * food["kcal100"] + 1e-9
    finally:
        conn.close()


def test_seed_csv_format():
    """种子文件的列和单元格满足导入约定。"""
    path = Path(db.__file__).parent / "seed" / "foods.csv"
    with path.open(encoding="utf-8", newline="") as file:
        rows = list(csv.reader(file))
    header, rows = rows[0], rows[1:]
    assert header == ["name", "alias", "category", "kcal100", "protein100", "fat100", "carb100", "fiber100", "default_g", "source"]
    assert len(rows) == SEED_COUNT
    assert all(len(row) == 10 for row in rows)
    names = [row[0] for row in rows]
    assert all(name != "" for name in names)
    assert len(set(names)) == len(names)
    owners = {}
    for row in rows:
        for term in set([row[0], *filter(None, row[1].split("|"))]):
            key = unicodedata.normalize("NFKC", term).strip().casefold()
            assert key not in owners, (term, owners.get(key), row[0])
            owners[key] = row[0]
    assert owners["比目鱼"] == owners["欧洲鳎"] == "比目鱼（生）"
    assert owners["马鲛鱼"] == "鲅鱼（生）"
    assert owners["扇贝柱"] == "扇贝（生）"
    assert all(names.count(name) == 1 for name in ("牛排", "牛肉", "魔芋面", "狭鳕鱼"))
    assert all(row[1] != "0" for row in rows)
    for row in rows:
        for index in (3, 4, 5, 6):
            float(row[index])


def test_beef_seed_aliases_and_raw_cuts(tmp_path, monkeypatch):
    """易混牛肉部位和旧的通用条目在识别入口仍可区分。"""
    monkeypatch.setattr(db, "DB_PATH", tmp_path / "dietcal.db")
    db.init_db()
    expected = {
        "牛扒": "牛排",
        "西冷": "西冷（生）",
        "外脊": "西冷（生）",
        "菲力": "菲力（生）",
        "牛柳": "菲力（生）",
        "牛里脊": "牛里脊",
        "牛里脊（生）": "菲力（生）",
        "菲力芯": "里脊芯（生）",
        "牛上脑": "上脑（生）",
        "牡蛎肉": "板腱（生）",
        "Short Rib": "牛小排（生）",
        "Chuck Short Rib": "肩胛小排（生）",
        "Rib Finger": "牛肋条（生）",
        "牛腱子": "牛腱（生）",
        "金钱腱": "金钱腱（后腱芯，生）",
        "牛筋": "牛蹄筋（生）",
        "熟牛肚": "牛肚（熟）",
        "百叶肚": "牛百叶（生）",
        "牛肉片": "牛肉",
        "涮用牛肉片": "涮牛肉片（生）",
        "涮锅牛肉卷": "牛肉卷（生）",
        "原切牛扒": "原切牛排（生）",
        "重组牛排": "合成牛排（生）",
    }
    with closing(db.connect()) as conn:
        assert conn.execute("SELECT alias FROM foods WHERE name='牛排'").fetchone()[0] == "牛扒"
        for term, name in expected.items():
            food, confidence, _, _ = match_food(conn, term)
            assert food is not None and food["name"] == name and confidence == 1, term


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
        assert conn.execute("PRAGMA user_version").fetchone()[0] == db.SCHEMA_VERSION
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
