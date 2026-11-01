import io
import zipfile
from datetime import timedelta

import pytest
from fastapi.testclient import TestClient

from app import db
from app.config import settings
from app.main import app
from app.routers.stats import _local_today


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setattr(db, 'DB_PATH', tmp_path / 'test.db')
    monkeypatch.setattr(settings, 'app_secret', 'test-secret')
    monkeypatch.setattr(settings, 'passcode', '2580')
    with TestClient(app) as c:
        c.post('/login', data={'passcode': '2580'})
        yield c


def test_manual_and_day(client):
    day = _local_today().isoformat()
    first = client.put(f'/api/expenditure/{day}', json={'total_kcal': 2350}).json()
    assert first['total_kcal'] == 2350
    assert first['last_sample_at'] is None
    second = client.put(f'/api/expenditure/{day}', json={'basal_kcal': 1700, 'active_kcal': 600, 'last_sample_at': '14:20'}).json()
    assert second['total_kcal'] == 2300
    assert second['last_sample_at'] == '14:20'
    assert client.get('/api/expenditure', params={'from': day, 'to': day}).json()['days'][0]['last_sample_at'] == '14:20'
    assert client.put(f'/api/expenditure/{day}', json={'total_kcal': 799}).status_code == 422
    assert client.put(f'/api/expenditure/{day}', json={'basal_kcal': 499}).status_code == 422
    assert client.put(f'/api/weight/{day}', json={'kg': 72.4}).json()['source'] == 'manual'
    assert client.put(f'/api/weight/{day}', json={'kg': 301}).status_code == 422
    today = client.get(f'/api/day/{day}').json()
    assert today['remaining_kcal'] == 1800
    assert today['target_mode'] == 'deficit'
    assert today['expenditure_partial'] is True
    yesterday = (_local_today() - timedelta(days=1)).isoformat()
    client.put(f'/api/expenditure/{yesterday}', json={'total_kcal': 2300, 'last_sample_at': '23:59'})
    assert client.get(f'/api/day/{yesterday}').json()['expenditure_partial'] is False
    assert client.delete(f'/api/expenditure/{day}').status_code == 204
    assert client.get(f'/api/day/{day}').json()['target_mode'] == 'fixed'
    assert client.get(f'/api/day/{day}').json()['remaining_kcal'] == 2100
    assert client.delete(f'/api/weight/{day}').status_code == 204


def _insert_intake(day: str, kcal: float) -> None:
    with db.connect() as conn:
        conn.execute(
            "INSERT INTO meals(eaten_at, slot, est_kcal) VALUES(?, 'lunch', ?)",
            (f'{day}T12:00:00', kcal),
        )


def _set_deficit_target(client, deficit_kcal: float = 800) -> None:
    response = client.put(
        '/api/targets',
        json={
            'kcal': 2100,
            'protein_g': 130,
            'carb_g': 250,
            'fat_g': 70,
            'deficit_kcal': deficit_kcal,
        },
    )
    assert response.status_code == 200


def test_remaining_kcal_deficit_mode_subtracts_intake(client):
    day = _local_today().isoformat()
    _set_deficit_target(client)
    client.put(f'/api/expenditure/{day}', json={'total_kcal': 2931})
    _insert_intake(day, 2110.83)

    body = client.get(f'/api/day/{day}').json()

    assert body['remaining_kcal'] == pytest.approx(20.17, abs=0.05)


def test_remaining_kcal_deficit_mode_zero_intake(client):
    day = _local_today().isoformat()
    _set_deficit_target(client)
    client.put(f'/api/expenditure/{day}', json={'total_kcal': 2931})

    body = client.get(f'/api/day/{day}').json()

    assert body['intake_kcal'] == 0
    assert body['remaining_kcal'] == pytest.approx(2131)


def test_remaining_kcal_deficit_mode_can_be_negative(client):
    day = _local_today().isoformat()
    _set_deficit_target(client)
    client.put(f'/api/expenditure/{day}', json={'total_kcal': 2931})
    _insert_intake(day, 2500)

    body = client.get(f'/api/day/{day}').json()

    assert body['remaining_kcal'] == pytest.approx(-369)


def test_remaining_kcal_fixed_mode_subtracts_intake(client):
    day = _local_today().isoformat()
    _set_deficit_target(client)
    _insert_intake(day, 500)

    body = client.get(f'/api/day/{day}').json()

    assert body['target_mode'] == 'fixed'
    assert body['remaining_kcal'] == pytest.approx(1600)


def test_import_stats_and_zip(client):
    a = (_local_today() - timedelta(days=1)).isoformat()
    b = _local_today().isoformat()
    def record(kind, day, value, unit, source, hour='08'):
        return f'<Record type="HKQuantityTypeIdentifier{kind}" value="{value}" unit="{unit}" startDate="{day} {hour}:00:00 +0800" sourceName="{source}" />'
    xml = ('<HealthData>' + ''.join([
        record('BasalEnergyBurned', a, 1600, 'kcal', 'Watch'),
        record('BasalEnergyBurned', a, 1600, 'kcal', 'iPhone'),
        record('ActiveEnergyBurned', a, 500, 'kcal', 'Watch'),
        record('ActiveEnergyBurned', a, 700, 'kcal', 'iPhone'),
        record('ActiveEnergyBurned', a, 0, 'kcal', 'iPhone', '09'),
        record('ActiveEnergyBurned', a, 10, 'kJ', 'Watch'),
        record('BasalEnergyBurned', b, 1800, 'kcal', 'iPhone'),
        record('BodyMass', a, 160, 'lb', 'Scale'),
        record('BodyMass', a, 72, 'kg', 'Scale', '09'),
        record('BodyMass', b, 71, 'kg', 'Scale'),
    ]) + '</HealthData>').encode()
    client.put(f'/api/expenditure/{b}', json={'total_kcal': 2500})
    client.put(f'/api/weight/{b}', json={'kg': 70})
    with db.connect() as conn:
        conn.execute("INSERT INTO meals(eaten_at,slot,est_kcal) VALUES(?, 'lunch', 1800)", (a + 'T12:00:00',))
    result = client.post('/api/expenditure/import', files={'file': ('export.xml', xml, 'application/xml')})
    assert result.status_code == 200, result.text
    # 手动填写的 b 日被 Apple 数据覆盖；a、b 两天都算导入。
    assert result.json()['days_imported'] == 2
    assert result.json()['days_skipped'] == 0
    assert result.json()['weight_days'] == 2
    assert result.json()['warnings']
    imports = client.get('/api/imports').json()
    assert imports['items']
    assert imports['items'][0]['filename'] == 'export.xml'
    assert imports['items'][0]['days_imported'] == result.json()['days_imported']
    assert imports['items'][0]['days_skipped'] == result.json()['days_skipped']
    assert imports['imports'] == imports['items']
    days = client.get('/api/expenditure', params={'from': a, 'to': b}).json()['days']
    assert [d['total_kcal'] for d in days] == [2100, 1800]
    assert [d['last_sample_at'] for d in days] == ['09:00', '08:00']
    weights = client.get('/api/weight', params={'from': a, 'to': b}).json()['days']
    assert [w['kg'] for w in weights] == [72, 71]
    stats = client.get('/api/stats', params={'from': a, 'to': b}).json()
    # b 日没有饮食记录，不计入有效日统计（只算 a）
    assert stats['avg_expenditure'] == 2100
    assert stats['avg_delta'] == -300
    assert stats['cumulative_deficit'] == 300
    assert stats['expenditure_series'] == [{'date': a, 'kcal': 2100}, {'date': b, 'kcal': 1800}]
    assert stats['weight_change'] == -1
    archive = io.BytesIO()
    with zipfile.ZipFile(archive, 'w') as z:
        z.writestr('apple_health_export/export.xml', xml)
    again = client.post('/api/expenditure/import', files={'file': ('export.zip', archive.getvalue(), 'application/zip')})
    assert again.status_code == 200
    assert again.json()['days_imported'] == 0
    assert again.json()['days_kept'] == 2
    assert again.json()['days_skipped'] == 0
    assert client.get('/api/expenditure', params={'from': a, 'to': b}).json()['days'] == days
    assert len(client.get('/api/imports').json()['items']) == 2
    before_expenditure = client.get('/api/expenditure', params={'from': a, 'to': b}).json()['days']
    before_weight = client.get('/api/weight', params={'from': a, 'to': b}).json()['days']
    assert client.delete('/api/imports').json() == {'cleared': 2}
    assert client.get('/api/imports').json()['items'] == []
    assert client.get('/api/expenditure', params={'from': a, 'to': b}).json()['days'] == before_expenditure
    assert client.get('/api/weight', params={'from': a, 'to': b}).json()['days'] == before_weight


def test_delete_single_import(client):
    with db.connect() as conn:
        conn.execute("INSERT INTO imports(filename) VALUES('one.xml')")
        conn.execute("INSERT INTO imports(filename) VALUES('two.xml')")
        import_id = conn.execute("SELECT id FROM imports ORDER BY id LIMIT 1").fetchone()[0]
    assert client.delete(f'/api/imports/{import_id}').status_code == 204
    assert len(client.get('/api/imports').json()['items']) == 1
    assert client.delete(f'/api/imports/{import_id}').status_code == 404


def test_import_limits_and_targets(client, monkeypatch):
    from app.routers import expenditure

    response = client.get('/api/targets')
    assert response.json()['deficit_kcal'] == 500
    payload = {'kcal': 2100, 'protein_g': 130, 'carb_g': 250, 'fat_g': 70, 'deficit_kcal': 600}
    assert client.put('/api/targets', json=payload).json()['deficit_kcal'] == 600
    assert client.put('/api/targets', json={**payload, 'deficit_kcal': 199}).status_code == 422
    monkeypatch.setattr(expenditure, 'MAX_SIZE', 5)
    too_large = client.post('/api/expenditure/import', files={'file': ('export.xml', b'<HealthData/>', 'application/xml')})
    assert too_large.status_code == 400 and '500 MB' in too_large.json()['detail']
    monkeypatch.setattr(expenditure, 'MAX_SIZE', 500 * 1024 * 1024)
    monkeypatch.setattr(expenditure, 'MAX_SECONDS', -1)
    timed_out = client.post('/api/expenditure/import', files={'file': ('export.xml', b'<HealthData/>', 'application/xml')})
    assert timed_out.status_code == 400 and '120 秒' in timed_out.json()['detail']
    assert client.get('/api/imports').json()['items'] == []


def _health_xml(day, *, value='1600', unit='kcal', kind='BasalEnergyBurned'):
    return (
        f'<HealthData><Record type="HKQuantityTypeIdentifier{kind}" value="{value}" '
        f'unit="{unit}" startDate="{day} 08:00:00 +0800" sourceName="iPhone" /></HealthData>'
    ).encode()


def _zip_bytes(**members):
    archive = io.BytesIO()
    with zipfile.ZipFile(archive, 'w') as z:
        for filename, content in members.items():
            z.writestr(filename, content)
    return archive.getvalue()


def test_import_zip_with_single_xml_fallback_and_rounds_lb(client):
    day = (_local_today() - timedelta(days=2)).isoformat()
    xml = _health_xml(day, value='161.2', unit='lb', kind='BodyMass')
    result = client.post(
        '/api/expenditure/import',
        files={'file': ('export.zip', _zip_bytes(**{'export_test.xml': xml}), 'application/zip')},
    )
    assert result.status_code == 200, result.text
    expected = round(161.2 * 0.4536, 2)
    assert client.get('/api/weight', params={'from': day, 'to': day}).json()['days'] == [
        {'date': day, 'kg': expected, 'source': 'apple'}
    ]


def test_import_zip_with_multiple_xml_uses_largest_candidate(client):
    day = (_local_today() - timedelta(days=2)).isoformat()
    smaller = _health_xml(day, value='1500')
    larger = _health_xml(day, value='1600') + b' ' * 32
    payload = _zip_bytes(**{
        'one.xml': smaller,
        'nested/two.xml': larger,
        '__MACOSX/._ignored.xml': b'<ignored />',
    })
    result = client.post('/api/expenditure/import', files={'file': ('export.zip', payload, 'application/zip')})
    assert result.status_code == 200, result.text
    assert result.json()['warnings'] == ['压缩包内有多个 XML，已选择最大的 two.xml']
    assert client.get('/api/expenditure', params={'from': day, 'to': day}).json()['days'][0]['basal_kcal'] == 1600


def test_import_zip_prefers_chinese_export_over_cda(client):
    day = (_local_today() - timedelta(days=2)).isoformat()
    payload = _zip_bytes(**{
        'apple_health_export/export_cda.xml': b'<ClinicalDocument />',
        'apple_health_export/导出.xml': _health_xml(day),
    })
    result = client.post('/api/expenditure/import', files={'file': ('export.zip', payload, 'application/zip')})
    assert result.status_code == 200, result.text
    assert result.json()['days_imported'] == 1


def test_import_zip_with_only_cda_is_rejected(client):
    result = client.post(
        '/api/expenditure/import',
        files={'file': ('export.zip', _zip_bytes(**{'apple_health_export/export_cda.xml': b'<ClinicalDocument />'}), 'application/zip')},
    )
    assert result.status_code == 400
    assert '没找到健康数据 XML（export.xml/导出.xml）' in result.json()['detail']


def test_import_is_idempotent_and_overrides_manual(client):
    imported_day = (_local_today() - timedelta(days=2)).isoformat()
    xml = _health_xml(imported_day)
    payload = {'file': ('export.xml', xml, 'application/xml')}
    first = client.post('/api/expenditure/import', files=payload)
    second = client.post('/api/expenditure/import', files={'file': ('export.xml', xml, 'application/xml')})
    assert first.status_code == second.status_code == 200
    assert first.json()['days_imported'] == 1
    assert second.json()['days_imported'] == 0
    assert second.json()['days_kept'] == 1
    assert client.get('/api/expenditure', params={'from': imported_day, 'to': imported_day}).json()['days'] == [
        {'date': imported_day, 'total_kcal': 1600.0, 'basal_kcal': 1600.0, 'active_kcal': 0.0, 'source': 'apple', 'last_sample_at': '08:00', 'last_sample_full': imported_day + ' 08:00', 'note': ''}
    ]

    manual_day = (_local_today() - timedelta(days=1)).isoformat()
    client.put(f'/api/expenditure/{manual_day}', json={'total_kcal': 2400})
    manual_result = client.post(
        '/api/expenditure/import',
        files={'file': ('export.xml', _health_xml(manual_day), 'application/xml')},
    )
    assert manual_result.status_code == 200
    # 新导入的数据永远优先：手动填写的记录会被 Apple 数据覆盖。
    assert manual_result.json()['days_imported'] == 1
    assert manual_result.json()['days_skipped'] == 0
    overridden = client.get('/api/expenditure', params={'from': manual_day, 'to': manual_day}).json()['days'][0]
    assert overridden['source'] == 'apple'
    assert overridden['total_kcal'] == 1600.0


def _snapshot(*records):
    return ('<HealthData>' + ''.join(
        f'<Record type="HKQuantityTypeIdentifierBasalEnergyBurned" value="{value}" unit="kcal" startDate="{day} {hour}:00:00 +0800" sourceName="iPhone" />'
        for day, hour, value in records
    ) + '</HealthData>').encode()


def _import_snapshot(client, *records):
    response = client.post('/api/expenditure/import', files={'file': ('export.xml', _snapshot(*records), 'application/xml')})
    assert response.status_code == 200, response.text
    return response.json()


def test_snapshots_keep_newest_cutoff_and_log(client):
    day = _local_today().isoformat()
    _import_snapshot(client, (day, '08', 2000))
    later = _import_snapshot(client, (day, '16', 1500))
    assert later['days_imported'] == 1 and later['days_kept'] == 0
    older = _import_snapshot(client, (day, '08', 3000))
    assert older['days_kept'] == 1 and older['days_skipped'] == 0
    assert '保留 1 天已有更新数据' in client.get('/api/imports').json()['items'][0]['warnings']
    row = client.get('/api/expenditure', params={'from': day, 'to': day}).json()['days'][0]
    assert (row['total_kcal'], row['last_sample_at'], row['last_sample_full']) == (1500, '16:00', day + ' 16:00')
    with db.connect() as conn:
        assert conn.execute('SELECT sample_count FROM daily_expenditure WHERE date=?', (day,)).fetchone()[0] == 1


def test_partial_overlap_and_legacy_null_cutoff(client):
    yesterday = (_local_today() - timedelta(days=1)).isoformat()
    today = _local_today().isoformat()
    _import_snapshot(client, (yesterday, '16', 1800), (today, '08', 1000))
    result = _import_snapshot(client, (yesterday, '08', 900), (today, '16', 1400))
    assert result['days_kept'] == 1 and result['days_imported'] == 1
    rows = client.get('/api/expenditure', params={'from': yesterday, 'to': today}).json()['days']
    assert [row['total_kcal'] for row in rows] == [1800, 1400]
    with db.connect() as conn:
        conn.execute('UPDATE daily_expenditure SET last_sample_full=NULL WHERE date=?', (yesterday,))
    result = _import_snapshot(client, (yesterday, '08', 900))
    assert result['days_imported'] == 1 and result['days_kept'] == 0
    assert client.get('/api/expenditure', params={'from': yesterday, 'to': yesterday}).json()['days'][0]['total_kcal'] == 900


def test_partial_day_is_replaced_by_full_day(client):
    day = (_local_today() - timedelta(days=3)).isoformat()
    partial = client.post('/api/expenditure/import', files={'file': ('export.xml', _snapshot((day, '08', 500)), 'application/xml')})
    assert partial.status_code == 200
    assert client.get('/api/expenditure', params={'from': day, 'to': day}).json()['days'][0]['total_kcal'] == 500.0

    full = client.post('/api/expenditure/import', files={'file': ('export.xml', _snapshot((day, '08', 500), (day, '20', 950)), 'application/xml')})
    assert full.status_code == 200
    assert full.json()['days_imported'] == 1
    assert client.get('/api/expenditure', params={'from': day, 'to': day}).json()['days'][0]['total_kcal'] == 1450.0


def test_import_overrides_manual_weight(client):
    day = (_local_today() - timedelta(days=4)).isoformat()
    assert client.put(f'/api/weight/{day}', json={'kg': 73.0}).json()['source'] == 'manual'
    xml = ('<HealthData>'
           f'<Record type="HKQuantityTypeIdentifierBodyMass" value="72.1" unit="kg" '
           f'startDate="{day} 07:00:00 +0800" sourceName="iPhone" />'
           '</HealthData>').encode()
    response = client.post('/api/expenditure/import', files={'file': ('export.xml', xml, 'application/xml')})
    assert response.status_code == 200
    weights = client.get('/api/weight', params={'from': day, 'to': day}).json()
    rows = weights['days'] + weights.get('items', [])
    assert rows and rows[0]['kg'] == 72.1
    assert rows[0]['source'] == 'apple'
