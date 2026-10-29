"""食物匹配与营养换算。"""

import difflib
import re
import sqlite3
import unicodedata
from decimal import Decimal, ROUND_HALF_UP
from typing import Optional


def normalize_name(raw: str) -> str:
    name = unicodedata.normalize("NFKC", raw).lower()
    # 丢弃括号中的说明，包含嵌套括号。
    previous = None
    while previous != name:
        previous = name
        name = re.sub(r"\([^()]*\)|\[[^\[\]]*\]|\{[^{}]*\}|（[^（）]*）|【[^【】]*】", "", name)
    return "".join(c for c in name if not c.isspace() and not unicodedata.category(c).startswith(("P", "S")))


def match_food(conn, raw: str) -> tuple[Optional[sqlite3.Row], float, str]:
    name = normalize_name(raw)
    if not name:
        return None, 0.0, "none"
    for alias in conn.execute("SELECT raw_name, food_id FROM aliases ORDER BY id"):
        if normalize_name(alias[0]) == name:
            row = conn.execute("SELECT * FROM foods WHERE id = ?", (alias[1],)).fetchone()
            if row is not None:
                return row, 1.0, "alias"
    rows = conn.execute("SELECT * FROM foods ORDER BY id").fetchall()
    for row in rows:
        if normalize_name(row["name"]) == name:
            return row, 1.0, "name"
    for row in rows:
        if any(normalize_name(alias) == name for alias in (row["alias"] or "").split("|") if alias and alias != "0"):
            return row, 1.0, "alias"
    best_row, best_score = None, 0.0
    for row in rows:
        candidates = [row["name"]] + [a for a in (row["alias"] or "").split("|") if a and a != "0"]
        for candidate in candidates:
            score = difflib.SequenceMatcher(None, name, normalize_name(candidate)).ratio()
            if score > best_score:
                best_row, best_score = row, score
    if best_score >= 0.72:
        return best_row, best_score * 0.85, "fuzzy"
    return None, 0.0, "none"


def round5(x: float) -> float:
    """就近取 5 的倍数；正负中点均远离零。"""
    return float((Decimal(str(x)) / Decimal(5)).quantize(Decimal("1"), rounding=ROUND_HALF_UP) * 5)


def compute_items(conn, vlm_items: list[dict]) -> dict:
    items = []
    stir_grams = fried_grams = 0.0
    for source in vlm_items:
        raw = source["name"]
        grams = float(source["grams"])
        method = source.get("method", "其他")
        confidence = float(source.get("confidence", 0))
        row, match_confidence, _ = match_food(conn, raw)
        matched = row is not None
        items.append({"food_id": row["id"] if matched else None, "name_raw": raw,
                      "name_norm": row["name"] if matched else normalize_name(raw),
                      "grams": grams, "method": method,
                      "kcal": round5(grams * row["kcal100"] / 100) if matched else 0.0,
                      "protein": round(grams * row["protein100"] / 100, 1) if matched else 0.0,
                      "fat": round(grams * row["fat100"] / 100, 1) if matched else 0.0,
                      "carb": round(grams * row["carb100"] / 100, 1) if matched else 0.0,
                      "is_oil": False, "confidence": confidence * match_confidence if matched else confidence,
                      "matched": matched})
        if method in ("炒", "煎"):
            stir_grams += grams
        elif method == "炸":
            fried_grams += grams
    kcal_food = sum(item["kcal"] for item in items)
    uncertain = any(item["confidence"] < 0.5 or not item["matched"] for item in items)
    oil_grams = min(stir_grams * 0.08, 20.0) + min(fried_grams * 0.15, 30.0)
    if oil_grams:
        oil = conn.execute("SELECT * FROM foods WHERE name = ?", ("花生油",)).fetchone()
        if oil is None:
            raise ValueError("食物库中缺少花生油")
        items.append({"food_id": oil["id"], "name_raw": "烹调油(假设)", "name_norm": oil["name"],
                      "grams": oil_grams, "method": "其他", "kcal": round5(oil_grams * oil["kcal100"] / 100),
                      "protein": round(oil_grams * oil["protein100"] / 100, 1),
                      "fat": round(oil_grams * oil["fat100"] / 100, 1),
                      "carb": round(oil_grams * oil["carb100"] / 100, 1),
                      "is_oil": True, "confidence": 1.0, "matched": True})
    total = sum(item["kcal"] for item in items)
    return {"items": items, "kcal_food": kcal_food, "kcal_total": total,
            "kcal_low": round5(total * 0.85 * (0.9 if uncertain else 1)),
            "kcal_high": round5(total * 1.15 * (1.1 if uncertain else 1)),
            **{key: round(sum(item[key] for item in items), 1) for key in ("protein", "fat", "carb")}}
