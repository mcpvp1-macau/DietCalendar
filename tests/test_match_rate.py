"""常见菜名覆盖率与新增匹配规则。"""
import csv
import sqlite3
from pathlib import Path

from app.services.nutrition import match_food

NAMES = [
    "番茄炒蛋", "青椒肉丝", "鱼香肉丝", "宫保鸡丁", "麻婆豆腐", "回锅肉",
    "红烧牛肉面", "兰州拉面", "螺蛳粉", "酸辣粉", "黄焖鸡米饭", "猪脚饭",
    "卤肉饭", "手抓饼", "煎饼果子", "肉夹馍", "生煎包", "小笼包", "麻辣烫",
    "关东煮", "炸鸡", "薯条", "汉堡", "披萨", "寿司", "蔬菜沙拉", "三明治",
    "拿铁", "珍珠奶茶", "无糖可乐",
]


def seed_connection():
    conn = sqlite3.connect(":memory:")
    conn.row_factory = sqlite3.Row
    conn.execute("CREATE TABLE foods (id INTEGER PRIMARY KEY, name TEXT, alias TEXT, kcal100 REAL, retired INTEGER NOT NULL DEFAULT 0)")
    conn.execute("CREATE TABLE aliases (id INTEGER PRIMARY KEY, raw_name TEXT, food_id INTEGER)")
    path = Path(__file__).resolve().parents[1] / "app/seed/foods.csv"
    with path.open(encoding="utf-8", newline="") as file:
        conn.executemany("INSERT INTO foods (name, alias, kcal100) VALUES (:name, :alias, :kcal100)", csv.DictReader(file))
    return conn


def test_match_rate():
    with seed_connection() as conn:
        missed = [name for name in NAMES if match_food(conn, name)[0] is None]
    print(f"未命中: {missed}; 命中率: {(len(NAMES) - len(missed)) / len(NAMES):.1%}")
    assert len(NAMES) - len(missed) >= 27


def test_independent_known_names():
    # 完整的独立复测名单尚未提供；先验证已知的三个菜名。
    names = ["鸡丝凉面", "小炒黄牛肉", "烧烤羊肉串"]
    with seed_connection() as conn:
        missed = [name for name in names if match_food(conn, name)[0] is None]
    print(f"独立名单已知项目未命中: {missed}; 命中: {len(names) - len(missed)}/{len(names)}")
    assert not missed


def test_western_foods_match_with_calories():
    with seed_connection() as conn:
        for name in ("薯条", "汉堡", "披萨", "寿司", "三明治"):
            row, _, _, _ = match_food(conn, name)
            assert row is not None, name
            assert row["kcal100"] > 0, name


def test_new_match_levels():
    with seed_connection() as conn:
        row, confidence, how, state = match_food(conn, "一份黄焖鸡米饭")
        assert (row["name"], confidence, how) == ("黄焖鸡米饭", 0.7, "substring")
        row, confidence, how, state = match_food(conn, "香辣鸡丁套餐")
        assert (row["name"], confidence, how) == ("香辣鸡丁", 0.7, "substring")
        row, confidence, how, state = match_food(conn, "宫保鸡肉")
        assert (row["name"], confidence, how) == ("宫保鸡丁", 0.55, "bigram")
