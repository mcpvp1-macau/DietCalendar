from datetime import date, timedelta

from fastapi.testclient import TestClient

from app import db
from app.config import settings
from app.main import app


def test_stats_only_count_effective_meal_days(tmp_path, monkeypatch):
    monkeypatch.setattr(db, 'DB_PATH', tmp_path / 'stats.db')
    monkeypatch.setattr(settings, 'app_secret', 'test-secret')
    monkeypatch.setattr(settings, 'passcode', '2580')
    days = [(date(2026, 1, 1) + timedelta(days=i)).isoformat() for i in range(5)]
    with TestClient(app) as client:
        client.post('/login', data={'passcode': '2580'})
        with db.connect() as conn:
            for day, kcal in zip(days[:3], (1000, 1500, 2000)):
                conn.execute("INSERT INTO meals(eaten_at,slot,est_kcal,est_protein) VALUES(?, 'lunch', ?, 60)", (day + 'T12:00:00', kcal))
            conn.execute("INSERT INTO meals(eaten_at,slot,est_kcal) VALUES(?, 'lunch', 0)", (days[3] + 'T12:00:00',))
            conn.execute("INSERT INTO meals(eaten_at,slot,est_kcal,deleted_at) VALUES(?, 'lunch', 500, '2026-01-06')", (days[4] + 'T12:00:00',))
        for day, kcal in zip((days[0], days[1], days[3], days[4]), (2000, 2500, 3000, 4000)):
            assert client.put(f'/api/expenditure/{day}', json={'total_kcal': kcal}).status_code == 200
        client.put(f'/api/weight/{days[4]}', json={'kg': 70})
        response = client.get('/api/stats', params={'from': days[0], 'to': days[-1]})
        assert response.status_code == 200
        stats = response.json()
        assert stats['avg_kcal'] == 1500
        assert stats['avg_protein'] == 60
        assert stats['avg_expenditure'] == 2250
        assert stats['avg_delta'] == -1000
        assert stats['cumulative_deficit'] == 2000
        assert stats['effective_days'] == stats['logged_days'] == 3
        assert stats['days_with_expenditure'] == 2
        assert stats['comparison_series'] == [
            {'date': days[0], 'intake': 1000, 'expenditure': 2000},
            {'date': days[1], 'intake': 1500, 'expenditure': 2500},
            {'date': days[2], 'intake': 2000, 'expenditure': None},
        ]
        assert len(stats['series']) == len(stats['expenditure_series']) == 5
        assert stats['series'][3]['kcal'] == 0
        assert stats['expenditure_series'][4]['kcal'] == 4000
        assert stats['weight_series'] == [{'date': days[4], 'kg': 70}]
