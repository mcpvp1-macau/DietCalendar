"""Local speech transcription and meal interpretation."""
import json
import re
import httpx
from opencc import OpenCC
from app.config import settings

PROMPT = '''你是饮食记录解析器。只输出 JSON：{"items":[{"name":"食物名","grams":数字,"method":"烹饪方式","source":"seed或pantry","pantry_id":可选数字}]}。只在用户明确说出做法词时填写 method，允许的做法为炒、煎、炸、烤、蒸、煮、生；未提及做法时 method 必须为空字符串 ""，不要推断做法。例：青菜一份 → method 为 ""；炒青菜 → method 为 "炒"；蒸蛋 → method 为 "蒸"。先扫描整句意图，按逗号、句号、分号、顿号及还有、和、以及分句。家里、家里买的、家里有、我有的、储藏库、自己买的、自己做的后面的食物标记 pantry，和、以及连接的食物延续该意图；标点或再吃了等新叙述结束该意图。其余为 seed。例：米饭一碗，家里的脱脂牛奶250毫升，青菜一份：只有牛奶为 pantry。家里有米饭和牛奶，再吃了青菜：米饭、牛奶为 pantry，青菜为 seed。从储藏库匹配 pantry_id，不存在则不填写。量词换算：一碗米饭约180g，一杯约250ml，一个鸡蛋约50g，一根香蕉约120g。无法确定时估算合理克数。
- 只输出真正的食物，忽略“加你的”“佐的”“这个”“那个”“计算一下”等非食物词。
- 名称必须是通用食物名，不要带“大/小/一份/三个”等修饰，不要带口语助词。
- 如果听到的词不像食物（无法确定是什么吃的），不要输出该项。
- 常见错字纠正：樱嘴豆=鹰嘴豆，咖哩=咖喱。'''

_simplifier = OpenCC("t2s")


def normalize_transcript(text):
    return _simplifier.convert(text).replace("脱汁牛奶", "脱脂牛奶")


PANTRY_HINTS = ("家里的", "家里有", "家里买", "我有的", "我买的", "储藏库", "自己买", "自己做的", "家里")


def apply_pantry_intent(text, items):
    # Punctuation starts a new scope; conjunctions carry the preceding intent.
    # STT may omit a pause after a measured quantity, e.g. 大虾仁100克米饭。
    text = re.sub(r'([0-9零一二两三四五六七八九十百半]+(?:毫升|千克|公斤|克|斤))(?!(?:和|以及|还有))(?=[\u4e00-\u9fff])', r'\1，', text)
    segments = re.split(r'([，,。；;、]|还有|以及|和)', text)
    spans = []
    pantry = False
    for segment in segments:
        if re.fullmatch(r'[，,。；;、]', segment or ''):
            pantry = False
            continue
        if segment in ('还有', '以及', '和'):
            continue
        if re.search(r'再吃|还吃|又吃', segment):
            pantry = False
        hint_positions = [segment.find(h) for h in PANTRY_HINTS if h in segment]
        if hint_positions:
            pos = min(hint_positions)
            spans.append((segment[:pos], pantry))
            pantry = True
            segment = segment[pos:]
        spans.append((segment, pantry))
    for item in items:
        name = str(item.get('name', '')).strip()
        matches = [(len(name), intent) for segment, intent in spans if name and name in segment]
        # Models sometimes expand a spoken short name (e.g. 鸡蛋 -> 水煮鸡蛋).
        if not matches and len(name) >= 2:
            matches = [(2, intent) for segment, intent in spans if name[-2:] in segment]
        item['source'] = 'pantry' if matches and matches[0][1] else 'seed'
        item.pop('pantry_id', None)
    return items

async def parse(text, pantry):
    async with httpx.AsyncClient(timeout=90, trust_env=False) as client:
        response = await client.post(settings.ollama_url.rstrip('/') + '/chat/completions', json={
            'model': settings.vision_model, 'temperature': 0, 'response_format': {'type': 'json_object'},
            'messages': [{'role':'system','content':PROMPT}, {'role':'user','content':f'储藏库：{json.dumps(pantry, ensure_ascii=False)}\n饮食记录：{text}'}]})
        response.raise_for_status()
        content = response.json()['choices'][0]['message']['content']
        content = re.sub(r'^```(?:json)?\s*|\s*```$', '', content.strip())
        result = json.loads(content)
        if not isinstance(result.get('items'), list) or not result['items']:
            raise ValueError('未识别到食物')
        apply_pantry_intent(text, result['items'])
        return result
