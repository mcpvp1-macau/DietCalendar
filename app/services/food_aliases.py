"""语音中常见的食物称呼。"""
import re

FOOD_ALIASES = {
    '青菜': ['小白菜', '上海青', '油菜'], '白菜': ['大白菜', '小白菜'],
    '西红柿': ['番茄'], '土豆': ['马铃薯'], '地瓜': ['红薯'],
    '鸡胸': ['鸡胸肉'], '牛奶': ['纯牛奶', '全脂牛奶'],
    '黄咖喱': ['黄咖喱酱'], '咖喱': ['黄咖喱酱'], '咖喱酱': ['黄咖喱酱'],
    '黄瓜': ['黄瓜'], '大黄瓜': ['黄瓜'], '小黄瓜': ['黄瓜'],
    '鹰嘴豆': ['鹰嘴豆（熟）'], '虾仁': ['虾仁（熟）'],
    '酸奶': ['原味酸奶'], '米饭': ['白米饭', '大米饭'], '瘦肉': ['猪里脊'],
}


CORRECTIONS = {
    "樱嘴豆": "鹰嘴豆", "鷹嘴豆": "鹰嘴豆", "营嘴豆": "鹰嘴豆",
    "黄咖哩": "黄咖喱", "咖哩": "咖喱", "咖喱酱": "黄咖喱酱",
    "蕎麦": "荞麦", "西蓝花": "西兰花", "花椰菜": "菜花",
    "土豆丝": "土豆", "西红柿蛋": "番茄鸡蛋汤",
    "鸡胸肉": "鸡胸肉", "鸡胸": "鸡胸肉",
}


def correct_voice_name(name):
    # Only exact dictionary keys are replaced, never parts of another food name.
    return CORRECTIONS.get(name, name)


def normalize_voice_name(name, conn=None):
    name = str(name).strip()
    prefix = r'(?:再吃了|我吃的|差不多|加了|还有|然后|这个|那个|大概|佐的|加的|(?:[零一二两三四五六七八九十百半几\d]+)(?:份|碗|杯|个|只|块|盘|根|些|小|大)|一些|些)'
    name = re.sub(r'^(?:' + prefix + r')+', '', name).strip()
    # Size adjectives can be part of a food's real name; remove only with a
    # reliable database match for the remaining name.
    if conn is not None:
        from app.services.nutrition import match_food
        candidate = re.sub(r'^(?:一点点|大|小)+', '', name).strip()
        if candidate and candidate != name:
            row, score, _, _ = match_food(conn, correct_voice_name(candidate))
            if row is not None and score >= 0.75:
                name = candidate
    return correct_voice_name(name)


def match_voice_food(conn, raw):
    from app.services.nutrition import match_food, normalize_name

    name = normalize_voice_name(raw, conn) or ""
    def scored(query):
        row, score, how, state = match_food(conn, query)
        if row:
            candidate, query_norm = normalize_name(row['name']), normalize_name(query)
            # Exact database aliases and the explicit synonym table are valid names.
            allowed = {normalize_name(v) for v in FOOD_ALIASES.get(query or '', [])}
            if query_norm in candidate and candidate not in allowed:
                extra = candidate.replace(query_norm, '', 1)
                if len(extra) >= 2 and re.sub(r'[炒蒸熟生煮煎炸烤]', '', extra):
                    score *= 0.5
        return row, score, how, state

    best = scored(name)
    allowed_aliases = {normalize_name(v) for v in FOOD_ALIASES.get(name, [])}
    if best[1] < 0.75:
        for alias in FOOD_ALIASES.get(name, []):
            candidate = scored(alias)
            if candidate[1] > best[1]:
                best = candidate
    # An explicit synonym entry is authoritative: accept the database row even
    # when the fuzzy score is low (e.g. 黄咖喱 -> 黄咖喱酱).
    if best[0] is not None and allowed_aliases:
        row_name = normalize_name(best[0]['name'])
        if row_name in allowed_aliases:
            best = (best[0], max(best[1], 0.9), best[2], best[3])
    return best
