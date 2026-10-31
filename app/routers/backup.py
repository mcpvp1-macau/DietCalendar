"""Portable SQLite and photo backups."""
import hashlib
import json
import os
import re
import shutil
import sqlite3
import stat
import tempfile
import zipfile
from datetime import datetime
from pathlib import Path, PurePosixPath

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile
from fastapi.responses import FileResponse

from app import db
from app.auth import require_user
from app.config import settings
from zoneinfo import ZoneInfo

router = APIRouter(tags=['备份'], dependencies=[Depends(require_user)])
CURRENT_SCHEMA = db.SCHEMA_VERSION
NAME = re.compile(r'^(?:dietcal-backup|pre-restore)-\d{8}-\d{6}(?:-\d+)?\.zip$')


def digest(path):
    h = hashlib.sha256()
    with path.open('rb') as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b''):
            h.update(chunk)
    return h.hexdigest()


def stats(path, photos):
    conn = sqlite3.connect(f'file:{path}?mode=ro', uri=True)
    try:
        counts = {table: conn.execute(f'SELECT COUNT(*) FROM {table}').fetchone()[0] for table in ('meals', 'items', 'foods', 'pantry')}
        counts['photos'] = photos
        total = conn.execute('SELECT COALESCE(SUM(est_kcal),0) FROM meals').fetchone()[0]
        version = conn.execute('PRAGMA user_version').fetchone()[0]
        if conn.execute('PRAGMA integrity_check').fetchone()[0] != 'ok':
            raise ValueError('数据库损坏')
        return counts, round(total, 1), version
    finally:
        conn.close()


def create_backup(prefix='dietcal-backup'):
    root = Path(db.DB_PATH).parent
    directory = root / 'backups'
    directory.mkdir(parents=True, exist_ok=True)
    now = datetime.now(ZoneInfo(settings.tz))
    base = f"{prefix}-{now:%Y%m%d-%H%M%S}"
    filename = base + '.zip'
    n = 1
    while (directory / filename).exists():
        filename = f'{base}-{n}.zip'
        n += 1
    with tempfile.TemporaryDirectory(dir=root) as temp:
        snapshot = Path(temp) / 'dietcal.db'
        source = db.connect()
        target = sqlite3.connect(snapshot)
        try:
            source.backup(target)
        finally:
            target.close()
            source.close()
        photo_root = root / 'photos'
        photos = sorted(p for p in photo_root.rglob('*') if p.is_file() and not p.is_symlink()) if photo_root.exists() else []
        counts, total, version = stats(snapshot, len(photos))
        manifest = {'app': 'dietcal', 'schema_version': version, 'created_at': now.isoformat(timespec='seconds'), 'counts': counts, 'total_kcal': total, 'sha256': {'db/dietcal.db': digest(snapshot)}}
        tmp_zip = Path(temp) / 'backup.zip'
        with zipfile.ZipFile(tmp_zip, 'w', compression=zipfile.ZIP_DEFLATED, compresslevel=6, allowZip64=True) as archive:
            archive.write(snapshot, 'db/dietcal.db')
            for photo in photos:
                archive.write(photo, 'photos/' + photo.relative_to(photo_root).as_posix())
            archive.writestr('manifest.json', json.dumps(manifest, ensure_ascii=False, indent=2))
        os.replace(tmp_zip, directory / filename)
    return {'id': filename, 'filename': filename, 'size': (directory / filename).stat().st_size, 'created_at': manifest['created_at'], 'counts': counts}


def backup_path(id):
    if not NAME.fullmatch(id):
        raise HTTPException(404, '备份不存在')
    path = Path(db.DB_PATH).parent / 'backups' / id
    if not path.is_file() or path.is_symlink():
        raise HTTPException(404, '备份不存在')
    return path


@router.post('/api/backup')
def create():
    return create_backup()


@router.get('/api/backup')
def listing():
    directory = Path(db.DB_PATH).parent / 'backups'
    items = []
    for path in sorted(directory.glob('*.zip'), reverse=True):
        if not NAME.fullmatch(path.name) or path.is_symlink():
            continue
        try:
            with zipfile.ZipFile(path) as archive:
                manifest = json.loads(archive.read('manifest.json'))
            items.append({'id': path.name, 'filename': path.name, 'size': path.stat().st_size, 'created_at': manifest['created_at'], 'counts': manifest['counts']})
        except (OSError, ValueError, KeyError, zipfile.BadZipFile):
            continue
    return {'items': sorted(items, key=lambda item: item['created_at'], reverse=True)}


@router.api_route('/api/backup/{id}/download', methods=['GET', 'HEAD'])
def download(id: str):
    path = backup_path(id)
    return FileResponse(path, filename=path.name, media_type='application/zip')


@router.delete('/api/backup/{id}')
def delete(id: str):
    backup_path(id).unlink()
    return {'ok': True}


def restore_db(snapshot):
    source = sqlite3.connect(f'file:{snapshot}?mode=ro', uri=True)
    target = db.connect()
    try:
        source.backup(target)
    finally:
        target.close()
        source.close()


@router.post('/api/backup/import')
def import_backup(file: UploadFile = File(...)):
    root = Path(db.DB_PATH).parent
    root.mkdir(parents=True, exist_ok=True)
    try:
        with tempfile.TemporaryDirectory(dir=root) as temp:
            stage = Path(temp)
            with zipfile.ZipFile(file.file) as archive:
                infos = archive.infolist()
                names = [i.filename for i in infos]
                if len(infos) > 100000 or sum(i.file_size for i in infos) > 20 * 1024**3:
                    raise ValueError('备份内容过大')
                if any(i.filename == 'manifest.json' and i.file_size > 1024**2 for i in infos):
                    raise ValueError('备份清单过大')
                if len(names) != len(set(names)) or 'manifest.json' not in names or 'db/dietcal.db' not in names:
                    raise ValueError('备份结构无效')
                for info in infos:
                    path = PurePosixPath(info.filename)
                    if (path.is_absolute() or '..' in path.parts or '\\' in info.filename or stat.S_ISLNK(info.external_attr >> 16)
                        or not (info.filename in ('manifest.json', 'db/dietcal.db') or (path.parts and path.parts[0] == 'photos' and len(path.parts) > 1))):
                        raise ValueError('备份包含不安全的路径')
                manifest = json.loads(archive.read('manifest.json'))
                version = manifest.get('schema_version')
                if manifest.get('app') != 'dietcal' or type(version) is not int or not 1 <= version <= CURRENT_SCHEMA:
                    raise ValueError('备份版本不受支持')
                archive.extractall(stage)
            snapshot = stage / 'db/dietcal.db'
            if digest(snapshot) != manifest['sha256']['db/dietcal.db']:
                raise ValueError('数据库校验失败')
            photo_root = stage / 'photos'
            photo_root.mkdir(exist_ok=True)
            photo_count = sum(1 for p in photo_root.rglob('*') if p.is_file())
            counts, _, actual_version = stats(snapshot, photo_count)
            if actual_version != version or counts != manifest['counts']:
                raise ValueError('备份统计或版本不一致')
            safety = create_backup('pre-restore')
            old_photos = stage / 'old-photos'
            live_photos = root / 'photos'
            moved = False
            installed = False
            try:
                if live_photos.exists():
                    os.replace(live_photos, old_photos)
                    moved = True
                os.replace(photo_root, live_photos)
                installed = True
                restore_db(snapshot)
                if version < CURRENT_SCHEMA:
                    db.init_db()
            except Exception:
                if installed:
                    shutil.rmtree(live_photos)
                if moved:
                    os.replace(old_photos, live_photos)
                with zipfile.ZipFile(backup_path(safety['id'])) as old:
                    old.extract('db/dietcal.db', stage / 'rollback')
                restore_db(stage / 'rollback/db/dietcal.db')
                raise
            return {'ok': True, 'restored': {k: counts[k] for k in ('meals', 'items', 'photos')}}
    except (ValueError, KeyError, TypeError, OSError, sqlite3.DatabaseError, zipfile.BadZipFile, json.JSONDecodeError) as exc:
        raise HTTPException(400, f'备份无效或恢复失败：{exc}') from exc
    finally:
        file.file.close()
