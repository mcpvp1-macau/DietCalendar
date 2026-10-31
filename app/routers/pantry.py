"""个人储藏库及营养标签草稿。"""
import sqlite3
import tempfile
from contextlib import closing
from datetime import datetime
from decimal import Decimal, ROUND_HALF_UP
from pathlib import Path
from typing import Literal

from fastapi import APIRouter, Depends, File, HTTPException, Query, UploadFile
from pydantic import BaseModel, Field

from app import db
from app.auth import require_user
from app.services import label_ocr, storage

router = APIRouter(tags=['储藏库'], dependencies=[Depends(require_user)])


class PantryCreate(BaseModel):
    name: str = Field(min_length=1)
    kcal100: float | None = Field(default=None, ge=0)
    serving_kcal: float | None = Field(default=None, ge=0)
    serving_protein: float | None = Field(default=None, ge=0)
    serving_fat: float | None = Field(default=None, ge=0)
    serving_carb: float | None = Field(default=None, ge=0)
    alias: str = ''
    category: str = ''
    protein100: float = Field(default=0, ge=0)
    fat100: float = Field(default=0, ge=0)
    carb100: float = Field(default=0, ge=0)
    fiber100: float = Field(default=0, ge=0)
    default_g: float = Field(default=100, gt=0)
    serving_label: str = ''
    source: Literal['MANUAL', 'LABEL'] = 'MANUAL'
    photo_key: str | None = None
    note: str = ''


class PantryUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1)
    kcal100: float | None = Field(default=None, ge=0)
    serving_kcal: float | None = Field(default=None, ge=0)
    serving_protein: float | None = Field(default=None, ge=0)
    serving_fat: float | None = Field(default=None, ge=0)
    serving_carb: float | None = Field(default=None, ge=0)
    alias: str | None = None
    category: str | None = None
    protein100: float | None = Field(default=None, ge=0)
    fat100: float | None = Field(default=None, ge=0)
    carb100: float | None = Field(default=None, ge=0)
    fiber100: float | None = Field(default=None, ge=0)
    default_g: float | None = Field(default=None, gt=0)
    serving_label: str | None = None
    source: Literal['MANUAL', 'LABEL'] | None = None
    photo_key: str | None = None
    note: str | None = None


def _convert(values, grams):
    for serving, per100 in (('serving_kcal', 'kcal100'), ('serving_protein', 'protein100'),
                            ('serving_fat', 'fat100'), ('serving_carb', 'carb100')):
        amount = values.pop(serving, None)
        if per100 not in values and amount is not None:
            values[per100] = float(Decimal(str(amount)) * 100 / Decimal(str(grams))) if per100 == 'kcal100' else amount * 100 / grams
    if 'kcal100' in values and values['kcal100'] is not None:
        values['kcal100'] = float(Decimal(str(values['kcal100'])).quantize(Decimal('0.1'), rounding=ROUND_HALF_UP))
    return values


def _get(conn, pantry_id):
    row = conn.execute('SELECT * FROM pantry WHERE id=?', (pantry_id,)).fetchone()
    if row is None:
        raise HTTPException(404, '储藏库条目不存在')
    return dict(row)


@router.get('/api/pantry')
async def list_pantry(q: str = '', limit: int = Query(default=50, ge=1, le=100)):
    with closing(db.connect()) as conn:
        if q:
            prefix, contains = q + '%', '%' + q + '%'
            rows = conn.execute('''SELECT * FROM pantry WHERE name LIKE ? OR alias LIKE ?
                ORDER BY CASE WHEN name LIKE ? OR alias LIKE ? THEN 0 ELSE 1 END,
                updated_at DESC, id DESC LIMIT ?''', (contains, contains, prefix, prefix, limit)).fetchall()
        else:
            rows = conn.execute('SELECT * FROM pantry ORDER BY updated_at DESC, id DESC LIMIT ?', (limit,)).fetchall()
        return {'items': [dict(row) for row in rows]}


@router.post('/api/pantry', status_code=201)
async def create_pantry(payload: PantryCreate):
    values = payload.model_dump(exclude_unset=True)
    values.pop('photo_key', None)  # The cover is derived from pantry_photos.
    if values.get('kcal100') is None and values.get('serving_kcal') is None:
        raise HTTPException(422, '请填写热量')
    if values.get('kcal100') is None:
        values.pop('kcal100', None)
    values = _convert(values, values.get('default_g', 100))
    with closing(db.connect()) as conn:
        try:
            with conn:
                cursor = conn.execute('INSERT INTO pantry (' + ','.join(values) + ') VALUES (' + ','.join('?' for _ in values) + ')', tuple(values.values()))
            return _get(conn, cursor.lastrowid)
        except sqlite3.IntegrityError as exc:
            raise HTTPException(409, '名称已存在') from exc


@router.post('/api/pantry/label')
async def label_draft(photo: UploadFile = File(...)):
    data = await photo.read()
    if len(data) > storage.MAX_UPLOAD_BYTES:
        raise HTTPException(413, '图片不能大于 20 MB')
    try:
        suffix = storage._detect_extension(data)
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / ('label' + suffix)
            path.write_bytes(data)
            result = label_ocr.read_label(path)
    except (storage.StorageError, ValueError) as exc:
        raise HTTPException(422, str(exc)) from exc
    result['warnings'].append('本地 OCR 读数，保存前请核对')
    return result


@router.put('/api/pantry/{pantry_id}')
async def update_pantry(pantry_id: int, payload: PantryUpdate):
    values = payload.model_dump(exclude_unset=True)
    values.pop('photo_key', None)  # The cover is derived from pantry_photos.
    if any(values.get(key, False) is None for key in ('name', 'kcal100', 'protein100', 'fat100', 'carb100', 'default_g', 'source')):
        raise HTTPException(422, '必填字段不能为 null')
    with closing(db.connect()) as conn:
        _get(conn, pantry_id)
        values = _convert(values, values.get('default_g', 100))
        try:
            with conn:
                assignments = [key + '=?' for key in values]
                assignments.append("updated_at=datetime('now','localtime')")
                conn.execute('UPDATE pantry SET ' + ','.join(assignments) + ' WHERE id=?', (*values.values(), pantry_id))
            return _get(conn, pantry_id)
        except sqlite3.IntegrityError as exc:
            raise HTTPException(409, '名称已存在') from exc


def _remove_files(keys):
    storage.remove_photo_files(keys)
    for key in keys:
        storage.raw_path(key).unlink(missing_ok=True)


def _sync_cover(conn, pantry_id):
    conn.execute("""UPDATE pantry SET photo_key=(SELECT photo_key FROM pantry_photos
        WHERE pantry_id=? ORDER BY CASE kind WHEN 'product' THEN 0 ELSE 1 END, position, id LIMIT 1),
        updated_at=datetime('now','localtime') WHERE id=?""", (pantry_id, pantry_id))


@router.delete('/api/pantry/{pantry_id}', status_code=204)
async def delete_pantry(pantry_id: int):
    with closing(db.connect()) as conn:
        _get(conn, pantry_id)
        with conn:
            keys = [r[0] for r in conn.execute('SELECT photo_key FROM pantry_photos WHERE pantry_id=?', (pantry_id,))]
            conn.execute('DELETE FROM pantry WHERE id=?', (pantry_id,))
        _remove_files(keys)


@router.get('/api/pantry/{pantry_id}/photos')
async def list_photos(pantry_id: int):
    with closing(db.connect()) as conn:
        _get(conn, pantry_id)
        rows = conn.execute("""SELECT id,kind,photo_key,created_at FROM pantry_photos WHERE pantry_id=?
            ORDER BY CASE kind WHEN 'product' THEN 0 ELSE 1 END, position, id""", (pantry_id,)).fetchall()
        return {'items': [{'id': r['id'], 'kind': r['kind'], 'url': storage.media_url(storage.view_key(r['photo_key'])), 'created_at': r['created_at']} for r in rows]}


@router.post('/api/pantry/{pantry_id}/photos', status_code=201)
async def add_photo(pantry_id: int, kind: Literal['label', 'product'], photo: UploadFile = File(...)):
    data = await photo.read()
    with closing(db.connect()) as conn:
        _get(conn, pantry_id)
        key = None
        try:
            conn.execute('BEGIN IMMEDIATE')
            rows = conn.execute('SELECT id,photo_key FROM pantry_photos WHERE pantry_id=? AND kind=? ORDER BY position,id', (pantry_id,kind)).fetchall()
            if kind == 'product' and len(rows) >= 5:
                raise HTTPException(409, '产品外观最多 5 张')
            try:
                key, _ = storage.save_upload(data, datetime.now())
            except storage.StorageError as exc:
                raise HTTPException(422, str(exc)) from exc
            old_keys = [r['photo_key'] for r in rows] if kind == 'label' else []
            if kind == 'label':
                conn.execute('DELETE FROM pantry_photos WHERE pantry_id=? AND kind=?', (pantry_id,kind))
            pos = conn.execute('SELECT COALESCE(MAX(position),-1)+1 FROM pantry_photos WHERE pantry_id=? AND kind=?', (pantry_id,kind)).fetchone()[0]
            cursor = conn.execute('INSERT INTO pantry_photos (pantry_id,photo_key,kind,position) VALUES (?,?,?,?)', (pantry_id,key,kind,pos))
            _sync_cover(conn, pantry_id)
            row = conn.execute('SELECT id,kind,created_at FROM pantry_photos WHERE id=?', (cursor.lastrowid,)).fetchone()
            conn.commit()
        except Exception:
            conn.rollback()
            if key: _remove_files([key])
            raise
        _remove_files(old_keys)
        return {**dict(row), 'url': storage.media_url(storage.view_key(key))}


@router.delete('/api/pantry/{pantry_id}/photos/{photo_id}', status_code=204)
async def delete_photo(pantry_id: int, photo_id: int):
    with closing(db.connect()) as conn:
        _get(conn, pantry_id)
        with conn:
            row = conn.execute('SELECT photo_key FROM pantry_photos WHERE pantry_id=? AND id=?', (pantry_id,photo_id)).fetchone()
            if row is None: raise HTTPException(404, '照片不存在')
            conn.execute('DELETE FROM pantry_photos WHERE id=?', (photo_id,))
            _sync_cover(conn, pantry_id)
        _remove_files([row['photo_key']])


@router.post('/api/pantry/{pantry_id}/photo')
async def pantry_photo(pantry_id: int, photo: UploadFile = File(...)):
    await add_photo(pantry_id, 'label', photo)
    with closing(db.connect()) as conn:
        return _get(conn, pantry_id)
