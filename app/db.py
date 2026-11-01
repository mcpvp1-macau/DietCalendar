"""数据库连接、结构与食物种子数据。"""

import csv
import logging
import os
import sqlite3
from pathlib import Path


def _db_path() -> Path:
    """确定数据库路径，默认目录不可写时使用本地目录。"""
    configured = os.environ.get("DATA_DIR")
    directory = Path(configured or "/data")
    if not configured:
        try:
            directory.mkdir(parents=True, exist_ok=True)
            if not os.access(str(directory), os.W_OK):
                directory = Path("./data")
        except OSError:
            directory = Path("./data")
    return directory / "dietcal.db"


DB_PATH = _db_path()
SCHEMA_VERSION = 18

SCHEMA = """
CREATE TABLE IF NOT EXISTS foods (
 id INTEGER PRIMARY KEY, name TEXT UNIQUE NOT NULL, alias TEXT DEFAULT '',
 category TEXT NOT NULL, kcal100 REAL NOT NULL, protein100 REAL NOT NULL,
 fat100 REAL NOT NULL, carb100 REAL NOT NULL, fiber100 REAL DEFAULT 0,
 default_g INTEGER DEFAULT 100, source TEXT NOT NULL, verified INTEGER DEFAULT 0,
 retired INTEGER NOT NULL DEFAULT 0
);
CREATE TABLE IF NOT EXISTS pantry (
 id INTEGER PRIMARY KEY, name TEXT NOT NULL UNIQUE, alias TEXT DEFAULT '',
 category TEXT DEFAULT '', kcal100 REAL NOT NULL, protein100 REAL NOT NULL DEFAULT 0,
 fat100 REAL NOT NULL DEFAULT 0, carb100 REAL NOT NULL DEFAULT 0,
 fiber100 REAL DEFAULT 0, default_g REAL NOT NULL DEFAULT 100,
 serving_label TEXT DEFAULT '', source TEXT NOT NULL DEFAULT 'MANUAL',
 photo_key TEXT, note TEXT DEFAULT '',
 created_at TEXT NOT NULL DEFAULT (datetime('now','localtime')),
 updated_at TEXT NOT NULL DEFAULT (datetime('now','localtime'))
);
CREATE TABLE IF NOT EXISTS meals (
 id INTEGER PRIMARY KEY, eaten_at TEXT NOT NULL,
 slot TEXT CHECK(slot IN ('breakfast','lunch','dinner','snack')),
 photo_key TEXT, thumb_key TEXT, note TEXT DEFAULT '',
 status TEXT DEFAULT 'pending' CHECK(status IN ('pending','ready','failed','confirmed')),
 est_kcal REAL, est_kcal_low REAL, est_kcal_high REAL, est_protein REAL,
 vlm_raw TEXT, deleted_at TEXT DEFAULT NULL,
 oil_mode TEXT NOT NULL DEFAULT 'auto' CHECK(oil_mode IN ('auto','manual','off')),
 created_at TEXT NOT NULL DEFAULT (datetime('now','localtime'))
);
CREATE TABLE IF NOT EXISTS items (
 id INTEGER PRIMARY KEY, meal_id INTEGER REFERENCES meals(id) ON DELETE CASCADE,
 food_id INTEGER REFERENCES foods(id), name_raw TEXT NOT NULL, name_norm TEXT NOT NULL,
 grams REAL NOT NULL, method TEXT DEFAULT '', kcal REAL NOT NULL, protein REAL NOT NULL,
 fat REAL NOT NULL, carb REAL NOT NULL, is_oil INTEGER DEFAULT 0,
 confidence REAL DEFAULT 0, user_edited INTEGER DEFAULT 0, manual INTEGER DEFAULT 0, rough INTEGER DEFAULT 0, rough_category TEXT, rough_match_food_id INTEGER, rough_match_name TEXT
);
CREATE TABLE IF NOT EXISTS aliases (
 id INTEGER PRIMARY KEY, raw_name TEXT UNIQUE NOT NULL,
 food_id INTEGER REFERENCES foods(id) ON DELETE CASCADE, hits INTEGER DEFAULT 0
);
CREATE TABLE IF NOT EXISTS targets (
 id INTEGER PRIMARY KEY, effective_from TEXT UNIQUE NOT NULL,
 kcal REAL NOT NULL, protein_g REAL NOT NULL, carb_g REAL NOT NULL, fat_g REAL NOT NULL
);
CREATE TABLE IF NOT EXISTS settings (key TEXT PRIMARY KEY, value TEXT);
CREATE TABLE IF NOT EXISTS daily_expenditure (
 date TEXT PRIMARY KEY, total_kcal REAL NOT NULL, basal_kcal REAL DEFAULT 0,
 active_kcal REAL DEFAULT 0, source TEXT NOT NULL CHECK(source IN ('manual','apple')),
 last_sample_at TEXT DEFAULT NULL, last_sample_full TEXT DEFAULT NULL, sample_count REAL DEFAULT NULL,
 note TEXT DEFAULT '', updated_at TEXT NOT NULL DEFAULT (datetime('now','localtime'))
);
CREATE TABLE IF NOT EXISTS body_weight (
 date TEXT PRIMARY KEY, kg REAL NOT NULL, source TEXT NOT NULL CHECK(source IN ('manual','apple')),
 updated_at TEXT NOT NULL DEFAULT (datetime('now','localtime'))
);
CREATE TABLE IF NOT EXISTS imports (
 id INTEGER PRIMARY KEY, filename TEXT, imported_at TEXT NOT NULL DEFAULT (datetime('now','localtime')),
 days_imported INTEGER DEFAULT 0, days_skipped INTEGER DEFAULT 0,
 range_from TEXT, range_to TEXT, warnings TEXT DEFAULT ''
);
CREATE INDEX IF NOT EXISTS idx_meals_eaten_at ON meals(eaten_at);
CREATE INDEX IF NOT EXISTS idx_items_meal_id ON items(meal_id);
CREATE INDEX IF NOT EXISTS idx_foods_name ON foods(name);
CREATE INDEX IF NOT EXISTS idx_foods_category ON foods(category);
"""


def connect() -> sqlite3.Connection:
    """连接数据库并启用并发和外键设置。"""
    Path(DB_PATH).parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(DB_PATH), timeout=5)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("PRAGMA foreign_keys=ON")
    conn.execute("PRAGMA busy_timeout=5000")
    return conn


def get_conn() -> sqlite3.Connection:
    """兼容现有调用，获取数据库连接。"""
    return connect()


def load_seed_foods(conn: sqlite3.Connection) -> tuple[int, int, int, int]:
    """按名称同步种子，保留已有 ID 和 verified；返回新增、更新、删除及退役数。"""
    path = Path(__file__).parent / "seed" / "foods.csv"
    with path.open(encoding="utf-8", newline="") as file:
        rows = list(csv.DictReader(file))
    for row in rows:
        if not row["fiber100"].strip():
            row["fiber100"] = None
    before = conn.execute("SELECT COUNT(*) FROM foods").fetchone()[0]
    conn.executemany(
        """INSERT INTO foods
        (name, alias, category, kcal100, protein100, fat100, carb100,
         fiber100, default_g, source, verified)
        VALUES (:name, :alias, :category, :kcal100, :protein100, :fat100,
                :carb100, :fiber100, :default_g, :source, 0)
        ON CONFLICT(name) DO UPDATE SET
          alias=excluded.alias, category=excluded.category, kcal100=excluded.kcal100,
          protein100=excluded.protein100, fat100=excluded.fat100, carb100=excluded.carb100,
          fiber100=excluded.fiber100, default_g=excluded.default_g, source=excluded.source,
          retired=0""", rows)
    added = conn.execute("SELECT COUNT(*) FROM foods").fetchone()[0] - before
    conn.execute("CREATE TEMP TABLE IF NOT EXISTS seed_food_names (name TEXT PRIMARY KEY)")
    conn.execute("DELETE FROM seed_food_names")
    conn.executemany("INSERT OR IGNORE INTO seed_food_names (name) VALUES (?)", ((row["name"],) for row in rows))
    deleted = conn.execute("""DELETE FROM foods WHERE name NOT IN (SELECT name FROM seed_food_names)
        AND NOT EXISTS (SELECT 1 FROM items WHERE items.food_id=foods.id)""").rowcount
    retired = conn.execute("""UPDATE foods SET retired=1 WHERE retired=0
        AND name NOT IN (SELECT name FROM seed_food_names)
        AND EXISTS (SELECT 1 FROM items WHERE items.food_id=foods.id)""").rowcount
    return added, len(rows) - added, deleted, retired


def init_db() -> None:
    """初始化表结构并同步食物种子。"""
    conn = connect()
    try:
        conn.executescript(SCHEMA)
        with conn:
            conn.execute("BEGIN")
            columns = {row["name"] for row in conn.execute("PRAGMA table_info(meals)")}
            if "deleted_at" not in columns:
                conn.execute("ALTER TABLE meals ADD COLUMN deleted_at TEXT DEFAULT NULL")
            if "oil_mode" not in columns:
                conn.execute("ALTER TABLE meals ADD COLUMN oil_mode TEXT NOT NULL DEFAULT 'auto' CHECK(oil_mode IN ('auto','manual','off'))")
            item_columns = {row["name"] for row in conn.execute("PRAGMA table_info(items)")}
            if "manual" not in item_columns:
                conn.execute("ALTER TABLE items ADD COLUMN manual INTEGER DEFAULT 0")
            if "rough" not in item_columns:
                conn.execute("ALTER TABLE items ADD COLUMN rough INTEGER DEFAULT 0")
            target_columns = {row["name"] for row in conn.execute("PRAGMA table_info(targets)")}
            if "deficit_kcal" not in target_columns:
                conn.execute("ALTER TABLE targets ADD COLUMN deficit_kcal REAL DEFAULT 500")
            expenditure_columns = {row["name"] for row in conn.execute("PRAGMA table_info(daily_expenditure)")}
            if "last_sample_at" not in expenditure_columns:
                conn.execute("ALTER TABLE daily_expenditure ADD COLUMN last_sample_at TEXT DEFAULT NULL")
            if "last_sample_full" not in expenditure_columns:
                conn.execute("ALTER TABLE daily_expenditure ADD COLUMN last_sample_full TEXT DEFAULT NULL")
            if "sample_count" not in expenditure_columns:
                conn.execute("ALTER TABLE daily_expenditure ADD COLUMN sample_count REAL DEFAULT NULL")
            food_columns = {row["name"] for row in conn.execute("PRAGMA table_info(foods)")}
            if "retired" not in food_columns:
                conn.execute("ALTER TABLE foods ADD COLUMN retired INTEGER NOT NULL DEFAULT 0")
            conn.execute("""CREATE TABLE IF NOT EXISTS meal_photos (
                id INTEGER PRIMARY KEY, meal_id INTEGER NOT NULL REFERENCES meals(id) ON DELETE CASCADE,
                photo_key TEXT NOT NULL, thumb_key TEXT, position INTEGER NOT NULL,
                role TEXT NOT NULL DEFAULT 'recognize' CHECK(role IN ('recognize','archive')),
                status TEXT NOT NULL DEFAULT 'pending' CHECK(status IN ('pending','ready','failed','skipped')),
                result_count INTEGER NOT NULL DEFAULT 0, contribution_kcal REAL NOT NULL DEFAULT 0,
                error TEXT DEFAULT '', created_at TEXT NOT NULL DEFAULT (datetime('now','localtime')),
                deleted_at TEXT DEFAULT NULL)""")
            conn.execute("CREATE INDEX IF NOT EXISTS idx_meal_photos_meal ON meal_photos(meal_id, position)")
            conn.execute("CREATE UNIQUE INDEX IF NOT EXISTS idx_meal_photos_pos ON meal_photos(meal_id, position) WHERE deleted_at IS NULL")
            if "source_photo_id" not in item_columns:
                conn.execute("ALTER TABLE items ADD COLUMN source_photo_id INTEGER REFERENCES meal_photos(id) ON DELETE SET NULL")
            if conn.execute("PRAGMA user_version").fetchone()[0] < 11:
                conn.execute("""INSERT INTO meal_photos (meal_id, photo_key, thumb_key, position, role, status, result_count)
                    SELECT m.id, m.photo_key, m.thumb_key, 0, 'recognize',
                    CASE WHEN m.status IN ('ready','confirmed') THEN 'ready' WHEN m.status='failed' THEN 'failed' ELSE 'pending' END,
                    (SELECT COUNT(*) FROM items i WHERE i.meal_id=m.id)
                    FROM meals m WHERE m.photo_key IS NOT NULL
                    AND NOT EXISTS (SELECT 1 FROM meal_photos p WHERE p.meal_id=m.id)""")
                conn.execute("PRAGMA user_version=11")
            photo_columns = {row["name"] for row in conn.execute("PRAGMA table_info(meal_photos)")}
            if "pending_since" not in photo_columns:
                conn.execute("ALTER TABLE meal_photos ADD COLUMN pending_since TEXT DEFAULT NULL")
            if "attempts" not in photo_columns:
                conn.execute("ALTER TABLE meal_photos ADD COLUMN attempts INTEGER NOT NULL DEFAULT 0")
            if conn.execute("PRAGMA user_version").fetchone()[0] < 12:
                conn.execute("PRAGMA user_version=12")
            for name in ("processing_at", "winning_variant"):
                if name not in photo_columns:
                    conn.execute(f"ALTER TABLE meal_photos ADD COLUMN {name} TEXT DEFAULT NULL")
            if conn.execute("PRAGMA user_version").fetchone()[0] < 13:
                conn.execute("PRAGMA user_version=13")
            if "fiber" not in item_columns:
                conn.execute("ALTER TABLE items ADD COLUMN fiber REAL DEFAULT 0")
            if "rough_category" not in item_columns:
                conn.execute("ALTER TABLE items ADD COLUMN rough_category TEXT")
            if "rough_match_food_id" not in item_columns:
                conn.execute("ALTER TABLE items ADD COLUMN rough_match_food_id INTEGER")
            if "rough_match_name" not in item_columns:
                conn.execute("ALTER TABLE items ADD COLUMN rough_match_name TEXT")
            for key in ("kcal", "protein", "fat", "carb"):
                if "override_per100_" + key not in item_columns:
                    conn.execute(f"ALTER TABLE items ADD COLUMN override_per100_{key} REAL")
            conn.execute("UPDATE items SET manual=0 WHERE manual=1 AND (food_id IS NOT NULL OR rough=1 OR name_raw LIKE '__pantry__:%')")
            from app.services import rough
            for key in ("kcal", "protein", "fat", "carb"):
                if "rough_per100_" + key not in item_columns:
                    conn.execute(f"ALTER TABLE items ADD COLUMN rough_per100_{key} REAL")
            for item in conn.execute("SELECT * FROM items WHERE rough=1 AND rough_per100_kcal IS NULL").fetchall():
                basis = rough.per100(item["name_raw"], item["method"], item["rough_category"])
                conn.execute("UPDATE items SET rough_per100_kcal=?, rough_per100_protein=?, rough_per100_fat=?, rough_per100_carb=? WHERE id=?", (*basis.values(), item["id"]))
            conn.execute("""CREATE TABLE IF NOT EXISTS pantry_photos (
                id INTEGER PRIMARY KEY, pantry_id INTEGER NOT NULL REFERENCES pantry(id) ON DELETE CASCADE,
                photo_key TEXT NOT NULL, kind TEXT NOT NULL CHECK (kind IN ('label','product')),
                position INTEGER NOT NULL DEFAULT 0, created_at TEXT NOT NULL DEFAULT (datetime('now','localtime')))""")
            conn.execute("CREATE INDEX IF NOT EXISTS idx_pantry_photos_pantry ON pantry_photos(pantry_id, kind, position)")
            if conn.execute("PRAGMA user_version").fetchone()[0] < 17:
                conn.execute("""INSERT INTO pantry_photos (pantry_id, photo_key, kind, position)
                    SELECT id, photo_key, 'label', 0 FROM pantry WHERE photo_key IS NOT NULL AND photo_key != ''
                    AND NOT EXISTS (SELECT 1 FROM pantry_photos WHERE pantry_id=pantry.id)""")
            if conn.execute("PRAGMA user_version").fetchone()[0] < SCHEMA_VERSION:
                conn.execute(f"PRAGMA user_version={SCHEMA_VERSION}")
            added, updated, deleted, retired = load_seed_foods(conn)
        logging.getLogger("uvicorn.error").info("种子库同步：新增 %d / 更新 %d / 删除 %d / 退役 %d", added, updated, deleted, retired)
    finally:
        conn.close()
