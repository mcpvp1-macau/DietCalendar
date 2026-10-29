from pathlib import Path

import pytest
from PIL import Image, ImageDraw, ImageFont

from app.services import label_ocr
from app.services.label_ocr import parse_label_text, read_label


def test_clean_label():
    result = parse_label_text('能量 284kJ\n蛋白质 3.1g\n脂肪 3.7g\n碳水化合物 4.8g\n钠 62mg')
    assert result['kcal100'] == 68
    assert (result['protein100'], result['fat100'], result['carb100']) == (3.1, 3.7, 4.8)
    assert result['sodium100'] == 62 and result['confidence'] == 1.0


def test_phone_label():
    result = parse_label_text('营养成分表\n每100克\n能量 221千焦\n蛋白质 1.5克\n脂肪 0.6克（含饱和脂肪 0克）\n碳水化合物 10.2克（含糖 5.8克）\n钠 0毫克')
    assert result['kcal100'] == pytest.approx(53, abs=1)
    assert (result['protein100'], result['fat100'], result['carb100']) == (1.5, 0.6, 10.2)
    assert result['basis'] == 'per100'


def test_label_values_on_next_line():
    result = parse_label_text('营养成分表\n每100ml\n能量\n284kJ\n3%\n蛋白质\n3.1g\n5%\n脂肪\n3.7g\n碳水化合物\n4.8g\n钠\n62mg')
    assert (result['kcal100'], result['protein100'], result['fat100'], result['carb100'], result['sodium100']) == (68, 3.1, 3.7, 4.8, 62)
    assert result['confidence'] == 1.0 and not result['warnings']


def test_synonyms_and_serving():
    result = parse_label_text('热量 120千卡\n蛋白 6.2克\n脂肪 4.0克\n碳水 15克')
    assert (result['kcal100'], result['protein100'], result['fat100'], result['carb100']) == (120, 6.2, 4, 15)
    assert parse_label_text('每份 45g\n能量 200kcal')['kcal100'] == 444


def test_unrecognized_and_ordered_rows():
    result = parse_label_text('Sak 3.19')
    assert result['protein100'] == 0 and result['confidence'] == 0
    assert '没读到营养成分表，请手动填写' in result['warnings']
    result = parse_label_text('能量 284kJ\nSak 3.1g\n脂肪 3.7g')
    assert result['protein100'] == 3.1
    result = parse_label_text('能量 284kJ\nSak 3.1g\n碳水 4.8g')
    assert result['protein100'] == 0 and result['fat100'] == 0 and result['warnings']
    assert parse_label_text('蛋白质 30mg')['protein100'] == 0


def test_read_label_preprocess(tmp_path, monkeypatch):
    monkeypatch.setattr(label_ocr, '_vlm_transcribe', lambda _: None)
    font_paths = ['/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf', '/System/Library/Fonts/PingFang.ttc']
    font_path = next((p for p in font_paths if Path(p).exists()), None)
    if not font_path:
        pytest.skip('No test font available')
    image = Image.new('RGB', (800, 600), 'white')
    draw = ImageDraw.Draw(image)
    font = ImageFont.truetype(font_path, 48)
    draw.text((40, 80), '能量 Energy 284kJ', font=font, fill='black')
    draw.text((40, 160), '蛋白质 Protein 3.1g', font=font, fill='black')
    path = tmp_path / 'label.png'
    image.save(path)
    assert read_label(path)['kcal100'] == 68


def test_vlm_garbled_falls_back_to_tesseract(tmp_path, monkeypatch):
    import pytesseract

    path = tmp_path / 'label.png'
    Image.new('RGB', (20, 20), 'white').save(path)
    text = '能量 284kJ\n蛋白质 3.1g\n脂肪 3.7g\n碳水 4.8g\n钠 62mg'
    monkeypatch.setattr(pytesseract, 'image_to_string', lambda *args, **kwargs: text)
    monkeypatch.setattr(label_ocr, '_vlm_transcribe', lambda _: '乱码')
    result = read_label(path)
    assert result['engine'] == 'tesseract' and result['raw_text'] == text
    assert result['alt_text'] == '乱码' and result['protein100'] == 3.1


def test_cross_check_disagreement(tmp_path, monkeypatch):
    import pytesseract

    path = tmp_path / 'label.png'
    Image.new('RGB', (20, 20), 'white').save(path)
    text = '能量 284kJ\n蛋白质 3.1g\n脂肪 3.7g\n碳水 4.8g\n钠 62mg'
    monkeypatch.setattr(pytesseract, 'image_to_string', lambda *args, **kwargs: text)
    monkeypatch.setattr(label_ocr, '_vlm_transcribe', lambda _: text.replace('3.1g', '3.5g'))
    result = read_label(path)
    assert result['engine'] == 'both' and result['protein100'] == 3.5
    assert any('不一致' in warning and '蛋白 3.1/3.5' in warning for warning in result['warnings'])
    assert result['confidence'] == pytest.approx(0.85)
