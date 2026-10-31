import os
import sqlite3
import subprocess
import sys
from pathlib import Path

SCRIPT = Path(__file__).resolve().parents[1] / 'scripts' / 'purge_orphans.py'


def test_preview_apply_preserves_active_and_pantry_files(tmp_path):
    db = sqlite3.connect(tmp_path / 'dietcal.db')
    db.executescript('''
        CREATE TABLE meals(id INTEGER PRIMARY KEY, deleted_at TEXT, photo_key TEXT, thumb_key TEXT);
        CREATE TABLE meal_photos(id INTEGER PRIMARY KEY, meal_id INTEGER, deleted_at TEXT, photo_key TEXT, thumb_key TEXT, position INTEGER);
        CREATE TABLE items(id INTEGER PRIMARY KEY, meal_id INTEGER, source_photo_id INTEGER);
        CREATE TABLE pantry(photo_key TEXT);
        CREATE TABLE pantry_photos(photo_key TEXT);
        INSERT INTO meals VALUES(1,NULL,'d/live.jpg','d/live_t.jpg'),(2,'deleted','d/dead.jpg',NULL);
        INSERT INTO meal_photos VALUES(1,1,NULL,'d/live.jpg','d/live_t.jpg',0),(2,2,NULL,'d/dead.jpg',NULL,0);
        INSERT INTO items VALUES(1,2,2);
        INSERT INTO pantry VALUES('d/pantry.jpg');
        INSERT INTO pantry_photos VALUES('d/extra.jpg');
    ''')
    db.commit()
    db.close()
    directory = tmp_path / 'photos' / 'd'
    directory.mkdir(parents=True)
    for name in ('live.jpg', 'live_orig.png', 'pantry_t.jpg', 'extra_orig.jpg', 'dead.jpg', 'dead_orig.heic', 'orphan.jpg'):
        (directory / name).write_bytes(b'x')
    outside = tmp_path / 'outside'
    outside.write_bytes(b'keep')
    (directory / 'link.jpg').symlink_to(outside)
    env = dict(os.environ, DATA_DIR=str(tmp_path))
    def run(*args):
        return subprocess.run([sys.executable, str(SCRIPT), *args], env=env, capture_output=True, text=True, check=True)
    preview = run()
    assert 'items=1, meal_photos=1, meals=1' in preview.stdout
    assert 'Files: 3, bytes: 3' in preview.stdout
    assert (directory / 'dead.jpg').exists()
    result = run('--apply')
    assert 'files=3, bytes=3, failed=0' in result.stdout
    assert 'skipping symlink' in result.stderr
    assert all((directory / name).exists() for name in ('live.jpg', 'live_orig.png', 'pantry_t.jpg', 'extra_orig.jpg'))
    assert outside.read_bytes() == b'keep'
    assert '无需清理' in run().stdout
