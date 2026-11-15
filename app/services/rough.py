"""未匹配食物按类别进行的粗略营养估算。"""

import re
from decimal import Decimal, ROUND_HALF_UP

_VALUES = {
    "凉菜": (80, 4.0, 4.0, 7.0), "面食带料": (250, 9.0, 11.0, 26.0),
    "浓酱汁菜": (170, 9.0, 10.0, 8.0), "主食": (150, 4.0, 3.0, 28.0), "禽肉": (190, 20.0, 11.0, 1.0),
    "畜肉": (250, 20.0, 17.0, 2.0), "水产": (130, 18.0, 5.0, 1.0),
    "蛋类": (150, 13.0, 10.0, 1.0), "乳制品": (100, 3.5, 4.0, 4.5),
    "豆制品": (140, 13.0, 7.0, 4.0), "蔬菜": (40, 2.5, 1.5, 5.0),
    "水果": (55, 0.5, 0.3, 13.0), "汤粥": (45, 2.0, 1.5, 6.0),
    "油炸": (320, 14.0, 20.0, 23.0), "甜点": (380, 5.0, 18.0, 50.0),
    "饮品": (45, 1.0, 1.0, 8.0), "混合菜品": (180, 8.0, 10.0, 15.0),
}
CATEGORY_DEFAULTS: dict[str, dict[str, float]] = {
    category: dict(zip(("kcal", "protein", "fat", "carb"), values))
    for category, values in _VALUES.items()
}
METHOD_FACTORS = {"蒸": 1.0, "煮": 1.0, "生": 1.0, "炒": 1.15,
                  "煎": 1.3, "炸": 1.7, "烤": 1.15, "其他": 1.0}
_RULES = (
    (r"(?:煎饼|馅饼|卷饼|披萨|汉堡|三明治|鸡肉卷)", "面食带料"),
    (r"炸|薯条|天妇罗|油条|酥", "油炸"),
    (r"凉拌|蒜泥|拍黄瓜|拌", "凉菜"),
    (r"咖喱(?!酱)|红烧|糖醋(?!汁)|干锅|麻辣|卤|酱爆", "浓酱汁菜"),
    (r"蛋糕|面包|饼干|甜点|冰淇淋|月饼|布丁", "甜点"),
    (r"汤|粥|羹|砂锅", "汤粥"),
    (r"饭|面|粉|线|馒头|包子|饺子|饼|馄饨|烧麦|寿司", "主食"),
    (r"鸡|鸭|鹅|翅|腿|胸", "禽肉"),
    (r"牛|猪|羊|肉|排骨|培根|火腿|香肠", "畜肉"),
    (r"鱼|虾|蟹|贝|鱿鱼|蛤|生蚝", "水产"),
    (r"蛋", "蛋类"), (r"奶|酸奶|芝士|奶酪|乳", "乳制品"),
    (r"豆腐|豆干|腐竹|豆浆|豆皮|毛豆", "豆制品"),
    (r"菜|蔬|菠菜|生菜|西兰花|蘑菇|菇|菌|瓜|茄|椒|甘蓝|秋葵|大葱|茼蒿|口蘑|豌豆|芦笋|朝鲜蓟", "蔬菜"),
    (r"果|莓|橙|苹果|香蕉|葡萄|西瓜|梨|桃|红毛丹|李子|柠檬(?!水)|红枣|莲雾|石榴|桑葚|荔枝|枇杷|柿子", "水果"),
    (r"茶|咖啡|可乐|汁|奶茶|啤酒|酒|汽水|酸奶饮", "饮品"),
)


def classify(name: str) -> str:
    return next((category for pattern, category in _RULES if re.search(pattern, name)), "混合菜品")


def match_seed(conn, name: str):
    """匹配种子名称或精确别名；包含匹配必须唯一。"""
    if not name:
        return None
    exact = conn.execute("SELECT id, name FROM foods WHERE retired=0 AND name=?", (name,)).fetchall()
    if len(exact) == 1:
        return exact[0]
    if exact:
        return None
    aliases = conn.execute("SELECT id, name FROM foods WHERE retired=0 AND instr('|' || alias || '|', '|' || ? || '|') > 0 LIMIT 2", (name,)).fetchall()
    if aliases:
        return aliases[0] if len(aliases) == 1 else None
    matches = conn.execute("SELECT id, name FROM foods WHERE retired=0 AND (instr(name, ?) > 0 OR instr(?, name) > 0) LIMIT 2", (name, name)).fetchall()
    return matches[0] if len(matches) == 1 else None


def per100(name: str, method: str, category: str | None = None) -> dict[str, float]:
    category = category if category in CATEGORY_DEFAULTS else classify(name)
    factor = METHOD_FACTORS.get(method, 1.0)
    if category in {"油炸", "甜点", "饮品", "汤粥"}:
        factor = 1.0
    elif method == "炒" and re.search(r"饭|面|粉", name):
        factor = 1.05
    values = CATEGORY_DEFAULTS[category]
    return {key: value * factor for key, value in values.items()}


def estimate(name: str, grams: float, method: str, conn=None) -> dict:
    category = classify(name)
    values = CATEGORY_DEFAULTS[category]
    basis = per100(name, method, category)
    factor = basis["kcal"] / values["kcal"]
    kcal = Decimal(str(basis["kcal"] * grams / 100))
    match = match_seed(conn, name) if conn is not None else None
    return {"rough_match_food_id": match["id"] if match else None, "rough_match_name": match["name"] if match else None, "category": category, "kcal": float((kcal / 5).quantize(Decimal("1"), rounding=ROUND_HALF_UP) * 5),
            "protein": round(values["protein"] * grams / 100, 1),
            "fat": round(values["fat"] * grams / 100 * factor, 1),
            "carb": round(values["carb"] * grams / 100, 1), "factor": factor, "per100": basis}
