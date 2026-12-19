import io
import json
import sqlite3
import zipfile

from fastapi.testclient import TestClient

from app import db
from app.main import create_app
from app.config import settings


def test_backup_restore_and_validation(tmp_path, monkeypatch):
    monkeypatch.setattr(db, 'DB_PATH', tmp_path / 'dietcal.db')
    monkeypatch.setattr(settings, 'passcode', '2580')
    monkeypatch.setattr(settings, 'app_secret', 'test-secret-key')
    db.init_db()
    conn = db.connect()
    with conn:
        conn.execute("INSERT INTO meals (eaten_at, est_kcal) VALUES ('2026-10-31', 123.4)")
    conn.close()
    (tmp_path / 'photos').mkdir()
    (tmp_path / 'photos' / 'test.jpg').write_bytes(b'photo')
    client = TestClient(create_app())
    for method, url in [('get', '/api/backup'), ('get', '/api/backup/foo/download'), ('delete', '/api/backup/foo'), ('post', '/api/backup/import')]:
        assert getattr(client, method)(url).status_code == 401
    client.post('/login', data={'passcode': '2580'})
    response = client.post('/api/backup')
    assert response.status_code == 200, response.text
    backup = response.json()
    content = client.get('/api/backup/' + backup['id'] + '/download').content
    assert len(content) == backup['size']
    conn = db.connect()
    with conn:
        conn.execute('DELETE FROM meals')
    conn.close()
    (tmp_path / 'photos' / 'test.jpg').unlink()
    restored = client.post('/api/backup/import', files={'file': ('backup.zip', content, 'application/zip')})
    assert restored.status_code == 200, restored.text
    assert restored.json()['restored'] == {'meals': 1, 'items': 0, 'photos': 1}
    assert (tmp_path / 'photos' / 'test.jpg').read_bytes() == b'photo'
    conn = db.connect()
    assert conn.execute('SELECT est_kcal FROM meals').fetchone()[0] == 123.4
    conn.close()
    assert len(list((tmp_path / 'backups').glob('pre-restore-*.zip'))) == 1
    with zipfile.ZipFile(io.BytesIO(content)) as source:
        entries = {name: source.read(name) for name in source.namelist()}
    manifest = json.loads(entries['manifest.json'])
    manifest['sha256']['db/dietcal.db'] = 'wrong'
    entries['manifest.json'] = json.dumps(manifest).encode()
    broken = io.BytesIO()
    with zipfile.ZipFile(broken, 'w') as target:
        for name, data in entries.items():
            target.writestr(name, data)
    assert client.post('/api/backup/import', files={'file': ('bad.zip', broken.getvalue())}).status_code == 400
    assert len(list((tmp_path / 'backups').glob('pre-restore-*.zip'))) == 1
    assert client.delete('/api/backup/' + backup['id']).status_code == 200
    assert len(client.get('/api/backup').json()['items']) == 1
