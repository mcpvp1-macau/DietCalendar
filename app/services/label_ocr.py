"""本地营养标签 OCR 与文本解析。"""
import base64
import re
import tempfile
from pathlib import Path

from PIL import Image, ImageFilter, ImageOps

# Register HEIF support for images opened directly by Pillow.
from app.services import images  # noqa: F401

_LABELS = {
    'kcal100': r'能量|热量|Energy',
    'protein100': r'蛋白质|蛋白|Protein',
    'fat100': r'脂肪|Fat',
    'carb100': r'碳水化合物|碳水|Carbohydrate',
    'fiber100': r'膳食纤维|纤维|Fiber',
    'sodium100': r'钠|Sodium',
}
_ORDER = ('kcal100', 'protein100', 'fat100', 'carb100', 'sodium100')
_NUMBER_UNIT = re.compile(r'(?<![\d.])(\d+(?:\.\d+)?)\s*(kcal|kj|千卡|千焦|mg|毫克|g|克)(?![a-z])', re.I)
_LABEL = re.compile('|'.join(f'(?P<{key}>{pattern})' for key, pattern in _LABELS.items()), re.I)


def _compatible(key, unit):
    unit = unit.lower()
    if key == 'kcal100':
        return unit in ('kcal', 'kj', '千卡', '千焦')
    if key == 'sodium100':
        return unit in ('mg', '毫克', 'g', '克')
    return unit in ('g', '克')


def _parse_label_text(text: str) -> tuple[dict, set[str]]:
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
        value, unit = float(match.group(1)), match.group(2).lower()
        if key == 'kcal100':
            energy_raw = raw
            if unit in ('kj', '千焦'):
                value /= 4.184
        elif key == 'sodium100' and unit in ('g', '克'):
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
            elif not segment.strip() and key not in found and line_no + 1 < len(lines):
                next_line = lines[line_no + 1]
                match = re.fullmatch(r'\s*' + _NUMBER_UNIT.pattern + r'\s*', next_line, re.I)
                if match and _compatible(key, match.group(2)):
                    assign(key, match, line[label.start():label.end()] + ' ' + match.group(0).strip())
                    consumed_lines.add(line_no + 1)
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
            'raw_text': text, 'warnings': warnings}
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
        response = httpx.post(
            settings.ollama_url.rstrip('/') + '/chat/completions',
            headers={'Authorization': 'Bearer ollama'},
            json={'model': settings.vision_model, 'messages': [{'role': 'user', 'content': [
                {'type': 'text', 'text': '逐行转写这张营养成分表里的所有文字，保留数字和单位，不要解释、不要总结。\n只输出表格文字。'},
                {'type': 'image_url', 'image_url': {'url': 'data:image/jpeg;base64,' + encoded}},
            ]}], 'temperature': 0, 'max_tokens': 800}, timeout=180)
        response.raise_for_status()
        content = response.json()['choices'][0]['message']['content']
        return content if isinstance(content, str) else None
    except Exception:
        return None


def read_label(image_path: Path) -> dict:
    import pytesseract

    with Image.open(image_path) as image:
        prepared = ImageOps.exif_transpose(image).convert('L')
        if prepared.width < 2000:
            prepared = prepared.resize((2000, round(prepared.height * 2000 / prepared.width)), Image.Resampling.LANCZOS)
        prepared = ImageOps.autocontrast(prepared).filter(ImageFilter.MedianFilter(3))
        results = [_parse_label_text(pytesseract.image_to_string(
            prepared, lang='chi_sim+eng', config=f'--psm {psm}')) for psm in (6, 4)]
    ocr, ocr_found = max(results, key=lambda result: len(result[1]))
    vlm_text = _vlm_transcribe(image_path)
    vlm, vlm_found = _parse_label_text(vlm_text or '')
    use_vlm = bool(vlm_text) and len(vlm_found) >= len(ocr_found)
    result = vlm if use_vlm else ocr
    result['engine'] = 'vlm' if use_vlm else 'tesseract'
    result['alt_text'] = ocr['raw_text'] if use_vlm else vlm_text
    if len(ocr_found) >= 3 and len(vlm_found) >= 3:
        result['engine'] = 'both'
        names = {'kcal100': '能量', 'protein100': '蛋白', 'fat100': '脂肪',
                 'carb100': '碳水', 'fiber100': '膳食纤维', 'sodium100': '钠'}
        differences = []
        for key in _LABELS:
            if key in ocr_found and key in vlm_found:
                a, b = ocr[key], vlm[key]
                if abs(a - b) > 0.1 * max(abs(a), abs(b)):
                    differences.append(f'{names[key]} {a:g}/{b:g}')
        if differences:
            result['warnings'].append('两次读数不一致，请核对：' + '、'.join(differences))
            result['confidence'] *= 0.85
    return result
