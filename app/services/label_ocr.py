"""标签识别只用本地 Ollama，禁止接入任何云 API。"""
import base64
import re
import tempfile
from pathlib import Path
from urllib.parse import urlsplit

# Register HEIF support for images opened directly by Pillow.
from app.services import images  # noqa: F401

_LABELS = {
    'kcal100': r'能量|热量|Energy',
    'protein100': r'蛋白质|蛋白|Protein',
    'fat100': r'脂肪|Fat',
    'carb100': r'碳水化合物|碳水|Carbohydrate',
    'fiber100': r'膳食纤维|纤维|Fiber',
    'sodium100': r'钠|Sodium',
    'calcium100': r'钙|Calcium',
}
_ORDER = ('kcal100', 'protein100', 'fat100', 'carb100', 'sodium100')
_NUMBER_UNIT = re.compile(r'(?<![\d.])(\d+(?:\.\d+)?)\s*(kcal|kj|千卡|千焦|mg|毫克|g|克)(?![a-z])', re.I)
_LABEL = re.compile('|'.join(f'(?P<{key}>{pattern})' for key, pattern in _LABELS.items()), re.I)


def _compatible(key, unit):
    unit = unit.lower()
    if key == 'kcal100':
        return unit in ('kcal', 'kj', '千卡', '千焦')
    if key in ('sodium100', 'calcium100'):
        return unit in ('mg', '毫克', 'g', '克')
    return unit in ('g', '克')


def _parse_label_text(text: str) -> tuple[dict, set[str]]:
    raw_text = text
    text = text.translate(str.maketrans('（）', '()'))
    text = re.sub(r'(千焦|千卡|毫克|克)\s*\(\s*(?:kj|kcal|mg|g)\s*\)', r'\1', text, flags=re.I)
    serving = re.search(r'每(?:份|袋|瓶|罐)\s*[:：]?\s*(\d+(?:\.\d+)?)\s*(g|克|ml|毫升)', text, re.I)
    has_per100 = bool(re.search(r'(?:每\s*)?100\s*(?:克|g|毫升|ml)', text, re.I))
    has_serving = bool(re.search(r'每(?:份|袋|瓶|罐)', text))
    serving_g = float(serving.group(1)) if serving else None
    basis = 'per_serving' if serving_g and serving_g > 0 and not has_per100 else 'per100'
    warnings = []
    if has_serving and not has_per100 and basis == 'per100':
        warnings.append('未读到每份的份量，按每100克或毫升处理')
    factor = 100 / serving_g if basis == 'per_serving' else 1
    result = {key: 0.0 for key in _LABELS}
    found = set()
    anchors = []
    unknown = []
    consumed_lines = set()
    energy_raw = ''

    def assign(key, match, raw):
        nonlocal energy_raw
        value = float(match.group(1))
        unit = (match.group(2) or ('千焦' if key == 'kcal100' else '毫克' if key in ('sodium100', 'calcium100') else '克')).lower()
        if key == 'kcal100':
            energy_raw = raw
            if unit in ('kj', '千焦'):
                value /= 4.184
        elif key in ('sodium100', 'calcium100') and unit in ('g', '克'):
            value *= 1000
        result[key] = float(round(value * factor)) if key == 'kcal100' else round(value * factor, 2)
        found.add(key)

    lines = text.splitlines()
    for line_no, line in enumerate(lines):
        labels = list(_LABEL.finditer(line))
        for i, label in enumerate(labels):
            key = label.lastgroup
            if key in _ORDER:
                anchors.append((line_no, _ORDER.index(key)))
            end = labels[i + 1].start() if i + 1 < len(labels) else len(line)
            segment = line[label.end():end]
            match = re.match(r'\s*[:：]?\s*' + _NUMBER_UNIT.pattern, segment, re.I)
            if match and key not in found and _compatible(key, match.group(2)):
                assign(key, match, line[label.start():label.end()] + match.group(0))
            elif key not in found and _LABEL.fullmatch(line.strip()) and line_no + 1 < len(lines):
                value_line_no = line_no + 1
                if re.fullmatch(r'\s*(?:(?:NRV|营养素参考值)\s*)?(?:\d+(?:\.\d+)?\s*)?[%％]\s*', lines[value_line_no], re.I):
                    value_line_no += 1
                if value_line_no < len(lines):
                    value_line = lines[value_line_no]
                    match = re.fullmatch(r'\s*(\d+(?:\.\d+)?)\s*(kcal|kj|千卡|千焦|mg|毫克|g|克)?\s*', value_line, re.I)
                    if match and (not match.group(2) or _compatible(key, match.group(2))):
                        assign(key, match, line.strip() + ' ' + value_line.strip())
                        consumed_lines.add(value_line_no)
        if not labels and line_no not in consumed_lines:
            matches = list(_NUMBER_UNIT.finditer(line))
            if len(matches) == 1 and not re.search(r'每(?:份|袋|瓶|罐|\s*100)', line):
                unknown.append((line_no, matches[0], line))

    # Only infer a gap bounded by recognized rows when every row and slot is unique.
    for (left_line, left_index), (right_line, right_index) in zip(anchors, anchors[1:]):
        candidates = [(n, m, line) for n, m, line in unknown if left_line < n < right_line]
        slots = [key for key in _ORDER[left_index + 1:right_index] if key not in found]
        if right_index > left_index and len(candidates) == len(slots) == 1:
            _, match, line = candidates[0]
            if _compatible(slots[0], match.group(2)):
                assign(slots[0], match, line.strip())
                unknown.remove(candidates[0])
    if unknown:
        warnings.append('部分读数无法确定对应成分，请逐项核对')
    hits = min(len(found), 5)
    if hits < 2:
        warnings.append('没读到营养成分表，请手动填写')
    confidence = hits / 5
    if has_serving and not has_per100 and basis == 'per100':
        confidence = min(confidence, 0.2)
    if confidence < 0.6:
        warnings.append('读数把握较低，请逐项核对')
    result_dict = {'name_guess': None, 'basis': basis, 'serving_g': serving_g,
            'serving_label': serving.group(0) if serving else '', **result,
            'energy_raw': energy_raw, 'confidence': confidence,
            'raw_text': raw_text, 'warnings': warnings}
    return result_dict, found


def parse_label_text(text: str) -> dict:
    return _parse_label_text(text)[0]


def _vlm_transcribe(image_path: Path) -> str | None:
    import httpx
    from app.config import Settings

    try:
        with tempfile.TemporaryDirectory() as directory:
            jpeg = Path(directory) / 'label.jpg'
            images.to_jpeg(Path(image_path), jpeg, max_side=1100)
            encoded = base64.b64encode(jpeg.read_bytes()).decode('ascii')
        settings = Settings()
        url = urlsplit(settings.ollama_url)
        if url.scheme != 'http' or url.hostname not in ('localhost', '127.0.0.1', '::1', 'host.docker.internal') or url.username or url.password:
            return None
        response = httpx.post(
            settings.ollama_url.rstrip('/') + '/chat/completions',
            headers={'Authorization': 'Bearer ollama'},
            json={'model': 'qwen3-vl:4b-instruct', 'messages': [{'role': 'user', 'content': [
                {'type': 'text', 'text': '逐行转写这张营养成分表里的所有文字，保留数字和单位，不要解释、不要总结。\n只输出表格文字。'},
                {'type': 'image_url', 'image_url': {'url': 'data:image/jpeg;base64,' + encoded}},
            ]}], 'temperature': 0, 'max_tokens': 800}, timeout=180, trust_env=False)
        response.raise_for_status()
        content = response.json()['choices'][0]['message']['content']
        return content if isinstance(content, str) else None
    except Exception:
        return None


def read_label(image_path: Path) -> dict:
    text = _vlm_transcribe(image_path)
    result = parse_label_text(text or '')
    result['engine'] = 'vlm'
    if not text:
        result['warnings'] = ['没读到营养成分表，请手动填写']
    return result
