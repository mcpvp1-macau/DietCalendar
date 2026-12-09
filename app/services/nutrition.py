"""食物匹配与营养换算。"""

import difflib
import re
import sqlite3
import unicodedata
from decimal import Decimal, ROUND_HALF_UP
from typing import Optional

from app.services import rough


def normalize_name(raw: str) -> str:
    name = unicodedata.normalize("NFKC", raw).lower()
    # 丢弃括号中的说明，包含嵌套括号。
    previous = None
    while previous != name:
        previous = name
        name = re.sub(r"\([^()]*\)|\[[^\[\]]*\]|\{[^{}]*\}|（[^（）]*）|【[^【】]*】", "", name)
    return "".join(c for c in name if not c.isspace() and not unicodedata.category(c).startswith(("P", "S")))


def _food_state(name: str) -> str:
    if any(mark in name for mark in ("熟", "卤", "煮", "蒸")):
        return "cooked"
    return "raw" if "生" in name or re.search(r"[（(][^）)]*[干鲜]", name) else "unknown"


def _food_forms(name: str) -> set[str]:
    # 凉皮、擀面皮与面类分开，避免仅因“面皮”中的“面”而误判。
    forms = set()
    for form in ("凉皮", "面皮", "沙拉", "面", "饭", "粉", "粥", "汤", "饮"):
        if form in name:
            forms.add("皮" if form in ("凉皮", "面皮") else form)
    if "皮" in forms:
        name = name.replace("凉皮", "").replace("面皮", "")
        if "面" not in name:
            forms.discard("面")
    return forms


def match_food(conn, raw: str) -> tuple[Optional[sqlite3.Row], float, str, str]:
    name = normalize_name(raw)
    if not name:
        return None, 0.0, "none", "unknown"
    rows = conn.execute("SELECT * FROM foods WHERE retired=0 ORDER BY id").fetchall()
    aliases = {}
    for alias in conn.execute("SELECT raw_name, food_id FROM aliases ORDER BY id"):
        aliases.setdefault(alias[1], []).append(alias[0])

    # 前缀状态词不属于食物名称，例如“熟面条”和“脱脂奶粉”。
    base = re.sub(r"^(去皮|带皮|全脂|脱脂|生|熟|卤|煮|蒸)+", "", name)
    candidates = []
    for row in rows:
        names = [(row["name"], "name")]
        names += [(a, "alias") for a in aliases.get(row["id"], [])]
        names += [(a, "alias") for a in (row["alias"] or "").split("|") if a and a != "0"]
        matches = [how for value, how in names if normalize_name(value) in {name, base}]
        if matches:
            candidates.append((row, "name" if "name" in matches else "alias"))
    if candidates:
        markers = ("去皮", "带皮", "全脂", "脱脂")
        requested = [marker for marker in markers if marker in raw]
        wanted_state = _food_state(raw)
        def rank(candidate):
            row = candidate[0]
            label = row["name"]
            marker_rank = sum(marker not in label for marker in requested)
            state = _food_state(label)
            if wanted_state == "unknown":
                # 识别对象通常是端上桌的菜，默认优先熟食。
                state_rank = {"cooked": 0, "unknown": 1, "raw": 2}[state]
                # 已有完整名称优先，避免新增的“米饭（熟）”覆盖“米饭”。
                if unicodedata.normalize("NFKC", raw).strip().lower() == unicodedata.normalize("NFKC", label).strip().lower():
                    state_rank = -1
            else:
                state_rank = 0 if state == wanted_state else (1 if state == "unknown" else 2)
            exact_name = unicodedata.normalize("NFKC", raw).strip().lower() == unicodedata.normalize("NFKC", label).strip().lower()
            return (0 if exact_name else 1), marker_rank, state_rank, row["id"]
        row, how = min(candidates, key=rank)
        return row, 1.0, how, _food_state(row["name"])
    stripped = re.sub(r"一份|大份|小份|半份|的|了", "", name)
    substring_row, substring_length = None, 0
    for row in rows:
        candidate = normalize_name(row["name"])
        if _food_forms(name) == _food_forms(candidate) and len(candidate) >= 2 and candidate in stripped and len(candidate) > substring_length:
            substring_row, substring_length = row, len(candidate)
    if substring_row is not None:
        return substring_row, 0.7, "substring", _food_state(substring_row["name"])

    bigram_row, common_length = None, 0
    for row in rows:
        candidate = normalize_name(row["name"])
        # find_longest_match finds a contiguous common substring, not a subsequence.
        length = difflib.SequenceMatcher(None, name, candidate, autojunk=False).find_longest_match().size
        if _food_forms(name) == _food_forms(candidate) and length >= 3 and length * 2 >= len(name) and length > common_length:
            bigram_row, common_length = row, length
    if bigram_row is not None:
        return bigram_row, 0.55, "bigram", _food_state(bigram_row["name"])
    best_row, best_score = None, 0.0
    for row in rows:
        candidates = [row["name"]] + [a for a in (row["alias"] or "").split("|") if a and a != "0"]
        for candidate in candidates:
            score = difflib.SequenceMatcher(None, name, normalize_name(candidate)).ratio()
            if score > best_score:
                best_row, best_score = row, score
    if best_score >= 0.72:
        return best_row, best_score * 0.85, "fuzzy", _food_state(best_row["name"])
    return None, 0.0, "none", "unknown"


def round5(x: float) -> float:
    """就近取 5 的倍数；正负中点均远离零。"""
    return float((Decimal(str(x)) / Decimal(5)).quantize(Decimal("1"), rounding=ROUND_HALF_UP) * 5)


def derive_oil(conn, items: list[dict], oil_mode: str = "auto") -> list[dict]:
    """Apply the selected cooking-oil policy to the supplied items."""
    if oil_mode == "manual":
        return list(items)
    result = [item for item in items if not item.get("is_oil")]
    if oil_mode == "off":
        return result
    if oil_mode != "auto":
        raise ValueError("无效的油模式")
    if result and all(item.get("no_auto_oil") for item in result):
        return result
    stir = sum(float(item.get("grams") or 0) for item in result if not item.get("no_auto_oil") and not item.get("rough") and item.get("method") in ("炒", "煎"))
    fried = sum(float(item.get("grams") or 0) for item in result if not item.get("no_auto_oil") and not item.get("rough") and item.get("method") == "炸")
    grams = min(stir * 0.08, 20.0) + min(fried * 0.15, 30.0)
    if grams > 0:
        oil = conn.execute("SELECT * FROM foods WHERE name = ?", ("花生油",)).fetchone()
        if oil is None:
            raise ValueError("食物库中缺少花生油")
        result.append({"food_id": oil["id"], "name_raw": "烹调油(假设)", "name_norm": "花生油",
                       "grams": grams, "method": "其他", "kcal": round5(grams * oil["kcal100"] / 100),
                       "protein": round(grams * oil["protein100"] / 100, 1),
                       "fat": round(grams * oil["fat100"] / 100, 1),
                       "carb": round(grams * oil["carb100"] / 100, 1),
                       "is_oil": True, "confidence": 1.0, "manual": False, "rough": False, "matched": True})
    return result


def kcal_bounds(total: float, items) -> tuple[float, float]:
    """全手填无区间；存在粗估则放宽；其余采用 ±15%。"""
    items = [dict(item) for item in items]
    if any(item.get("rough") for item in items):
        return total * 0.7, total * 1.35
    if items and all(item.get("manual") and item.get("food_id") is None
                     and item.get("pantry_id") is None
                     and not str(item.get("name_raw") or "").startswith("__pantry__:")
                     for item in items):
        return total, total
    return total * 0.85, total * 1.15


def compute_items(conn, vlm_items: list[dict]) -> dict:
    items = []
    for source in vlm_items:
        raw = source["name"]
        grams = float(source["grams"])
        method = source.get("method", "其他")
        confidence = float(source.get("confidence", 0))
        row, match_confidence, _, state = match_food(conn, raw)
        matched = row is not None
        estimated = rough.estimate(raw, grams, method, conn) if not matched else None
        items.append({"food_id": row["id"] if matched else None, "name_raw": raw,
                      "name_norm": row["name"] if matched else normalize_name(raw),
                      "grams": grams, "method": method,
                      "kcal": round5(grams * row["kcal100"] / 100) if matched else estimated["kcal"],
                      "protein": round(grams * row["protein100"] / 100, 1) if matched else estimated["protein"],
                      "fat": round(grams * row["fat100"] / 100, 1) if matched else estimated["fat"],
                      "carb": round(grams * row["carb100"] / 100, 1) if matched else estimated["carb"],
                      "is_oil": False, "confidence": confidence * match_confidence if matched else 0.3,
                      "matched": matched, "rough": not matched, "state": state,
                      **({key: estimated[key] for key in ("category", "rough_match_food_id", "rough_match_name", "per100")} if estimated else {})})
    kcal_food = sum(item["kcal"] for item in items)
    items = derive_oil(conn, items, "auto")
    total = sum(item["kcal"] for item in items)
    low, high = kcal_bounds(total, items)
    return {"items": items, "kcal_food": kcal_food, "kcal_total": total,
            "kcal_low": low, "kcal_high": high,
            **{key: round(sum(item[key] for item in items), 1) for key in ("protein", "fat", "carb")}}
