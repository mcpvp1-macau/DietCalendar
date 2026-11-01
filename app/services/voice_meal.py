"""Local speech transcription and meal interpretation."""
import json
import re
import httpx
from app.config import settings

PROMPT = '''你是饮食记录解析器。只输出 JSON：{"items":[{"name":"食物名","grams":数字,"method":"烹饪方式","source":"seed或pantry","pantry_id":可选数字}]}。家里的、家里有的、储藏库的、自己买的食物 source=pantry，从提供的储藏库列表匹配并填写 pantry_id；其余 source=seed。量词换算：一碗米饭约180g，一杯约250ml，一个鸡蛋约50g，一根香蕉约120g，两块肉约100g。无法确定时估算合理克数。'''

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
        # The model may extend a possessive to earlier clauses. Bind it to the
        # clause containing the named food rather than trusting its source field.
        clauses = re.split(r"[，,。；;、]", text)
        for item in result['items']:
            name = str(item.get('name', '')).strip()
            matching = [c for c in clauses if name and (name in c or (len(name) >= 2 and name[-2:] in c))]
            personal = any(re.search(r'家里的|家里有的|储藏库的|自己买的', c) for c in matching)
            item['source'] = 'pantry' if personal else 'seed'
            if not personal:
                item.pop('pantry_id', None)
            elif item.get('pantry_id') not in {p['id'] for p in pantry}:
                item.pop('pantry_id', None)
        return result
