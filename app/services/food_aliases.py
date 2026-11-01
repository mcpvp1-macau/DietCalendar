"""语音中常见的食物称呼。"""
import re

FOOD_ALIASES = {
    '青菜': ['小白菜', '上海青', '油菜'], '白菜': ['大白菜', '小白菜'],
    '西红柿': ['番茄'], '土豆': ['马铃薯'], '地瓜': ['红薯'],
    '鸡胸': ['鸡胸肉'], '牛奶': ['纯牛奶', '全脂牛奶'],
    '酸奶': ['原味酸奶'], '米饭': ['白米饭', '大米饭'], '瘦肉': ['猪里脊'],
}


def normalize_voice_name(name):
    name = re.sub(r'(?:一|两|二|几|\d+)(?:份|碗|杯|个|只|块|盘|些|点儿?)|一些|点儿', '', name)
    return re.sub(r'^(?:两|几个)', '', name).strip()


def match_voice_food(conn, raw):
    from app.services.nutrition import match_food, normalize_name

    name = normalize_voice_name(raw)
    def scored(query):
        row, score, how, state = match_food(conn, query)
        if row:
            candidate, query_norm = normalize_name(row['name']), normalize_name(query)
            # Exact database aliases and the explicit synonym table are valid names.
            allowed = {normalize_name(v) for v in FOOD_ALIASES.get(query, [])}
            if query_norm in candidate and candidate not in allowed:
                extra = candidate.replace(query_norm, '', 1)
                if len(extra) >= 2 and re.sub(r'[炒蒸熟生煮煎炸烤]', '', extra):
                    score *= 0.5
        return row, score, how, state

    best = scored(name)
    if best[1] < 0.75:
        for alias in FOOD_ALIASES.get(name, []):
            candidate = scored(alias)
            if candidate[1] > best[1]:
                best = candidate
    return best
