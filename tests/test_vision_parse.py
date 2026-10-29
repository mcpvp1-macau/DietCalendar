"""视觉输出解析测试，可直接运行。"""

from app.services.vision import VisionError, build_messages, parse_response


def test_fenced_json():
    result = parse_response('```json\n{"items":[{"name":"米饭","grams":180,"method":"蒸","confidence":0.8}]}\n```')
    assert result["items"][0]["grams"] == 180


def test_surrounding_text():
    assert parse_response('好的： {"items":[{"name":"饭","grams":1,"method":"煮","confidence":0}]} 完毕')["items"][0]["name"] == "饭"


def test_single_quotes_and_trailing_commas():
    result = parse_response("{'items': [{'name': '米饭', 'grams': '180g', 'method': '未知', 'confidence': 1.7,}],}")
    assert result["items"][0]["grams"] == 180
    assert result["items"][0]["method"] == "其他"
    assert result["items"][0]["confidence"] == 1


def test_json_trailing_comma():
    assert parse_response('{"items":[{"name":"饭","grams":3,"confidence":0.5,}],}')['items'][0]['method'] == '其他'


def test_empty_items():
    try:
        parse_response('{"items":[]}')
    except VisionError as exc:
        assert str(exc) == "模型没有识别出食物"
    else:
        raise AssertionError("空列表应抛错")


def test_invalid_values():
    for grams in (0, 2001, 'nan'):
        try:
            parse_response('{"items":[{"name":"饭","grams":"%s","confidence":0.5}]}' % grams)
        except VisionError:
            continue
        raise AssertionError("无效克数应抛错")


def test_messages():
    assert build_messages(b'abc')[0]['content'][1]['image_url']['url'] == 'data:image/jpeg;base64,YWJj'


if __name__ == "__main__":
    tests = [test_fenced_json, test_surrounding_text, test_single_quotes_and_trailing_commas,
             test_json_trailing_comma, test_empty_items, test_invalid_values, test_messages]
    for test in tests:
        test()
    print("vision: {} tests passed".format(len(tests)))
