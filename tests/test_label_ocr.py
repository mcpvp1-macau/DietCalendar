from pathlib import Path

import pytest
from PIL import Image, ImageDraw, ImageFont

from app.services.label_ocr import parse_label_text, read_label


def test_clean_label():
    result = parse_label_text('能量 284kJ\n蛋白质 3.1g\n脂肪 3.7g\n碳水化合物 4.8g\n钠 62mg')
    assert result['kcal100'] == 68
    assert (result['protein100'], result['fat100'], result['carb100']) == (3.1, 3.7, 4.8)
    assert result['sodium100'] == 62 and result['confidence'] == 1.0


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


def test_read_label_preprocess(tmp_path):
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
