import pytest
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


def test_vlm_failure_returns_empty_fields(tmp_path, monkeypatch):
    monkeypatch.setattr(label_ocr, '_vlm_transcribe', lambda _: None)
    result = read_label(tmp_path / 'label.png')
    assert result['engine'] == 'vlm' and result['raw_text'] == ''
    assert result['confidence'] == 0
    assert all(result[key] == 0 for key in ('kcal100', 'protein100', 'fat100', 'carb100', 'fiber100', 'sodium100'))
    assert result['warnings'] == ['没读到营养成分表，请手动填写']


def test_read_label_uses_vlm_text(tmp_path, monkeypatch):
    text = '能量 284kJ\n蛋白质 3.1g\n脂肪 3.7g\n碳水 4.8g\n钠 62mg'
    monkeypatch.setattr(label_ocr, '_vlm_transcribe', lambda _: text)
    result = read_label(tmp_path / 'label.png')
    assert result['engine'] == 'vlm' and result['raw_text'] == text
    assert (result['kcal100'], result['protein100'], result['fat100'], result['carb100']) == (68, 3.1, 3.7, 4.8)
    assert 'alt_text' not in result


def test_real_milk_label_transcription():
    raw_text = '''营养成分表
项目 / 每100毫升 / 营养素参考值%
能量
200千焦(kJ)
2%
蛋白质
4.0克(g)
7%
脂肪
1.0克(g)
2%
碳水化合物
5.6克(g)
2%
钠
60毫克(mg)
3%
钙
130毫克(mg)
16%'''
    result = parse_label_text(raw_text)
    assert result['kcal100'] == round(200 / 4.184) == 48
    assert (result['protein100'], result['fat100'], result['carb100']) == (4.0, 1.0, 5.6)
    assert (result['sodium100'], result['calcium100']) == (60, 130)
    assert result['basis'] == 'per100' and result['confidence'] >= 0.8
    assert result['raw_text'] == raw_text


def test_two_line_values_without_nrv_and_default_units():
    result = parse_label_text('每100克\n能量\n200\n蛋白质\n4.0\n脂肪\n1.0\n碳水化合物\n5.6\n钠\n60')
    assert (result['kcal100'], result['protein100'], result['fat100'], result['carb100'], result['sodium100']) == (48, 4, 1, 5.6, 60)
    assert result['confidence'] == 1


def test_two_line_units_and_percentages():
    result = parse_label_text('每100g\n能量\nNRV%\n200千焦（kJ）\n蛋白质\n4.0 克\n脂肪\n4.0g\n碳水\n2%\n5.6克（g）\n钠\n60毫克（mg）\n蛋白质\n8g')
    assert (result['kcal100'], result['protein100'], result['fat100'], result['carb100'], result['sodium100']) == (48, 4, 4, 5.6, 60)
    assert parse_label_text('能量\n2%\n蛋白质\n7%')['confidence'] == 0
