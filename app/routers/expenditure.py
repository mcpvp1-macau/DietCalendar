"""全天消耗、体重与 Apple 健康导入。"""

import json
import math
import os
import tempfile
import time
import zipfile
from contextlib import closing
from datetime import datetime, timedelta
from pathlib import Path
from xml.etree import ElementTree as ET
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Depends, File, HTTPException, Query, UploadFile
from pydantic import BaseModel, Field
from starlette.concurrency import run_in_threadpool

from app import db
from app.auth import require_user
from app.routers.stats import _local_today, _parse_date

router = APIRouter(tags=["消耗与体重"], dependencies=[Depends(require_user)])
MAX_SIZE = 500 * 1024 * 1024
MAX_SECONDS = 120


class ExpenditureIn(BaseModel):
    total_kcal: float | None = Field(default=None, ge=800, le=8000, allow_inf_nan=False)
    basal_kcal: float | None = Field(default=None, ge=500, le=4000, allow_inf_nan=False)
    active_kcal: float | None = Field(default=None, ge=0, le=5000, allow_inf_nan=False)
    last_sample_at: str | None = Field(default=None, pattern=r"^(?:[01]\d|2[0-3]):[0-5]\d$")
    note: str = ""


class WeightIn(BaseModel):
    kg: float = Field(ge=20, le=300, allow_inf_nan=False)


def _day(value: str) -> str:
    parsed = _parse_date(value, "date", _local_today())
    if parsed.isoformat() != value or parsed > _local_today() + timedelta(days=1):
        raise HTTPException(422, "日期无效或晚于明天")
    return value


def _range(start: str | None, end: str | None) -> tuple[str, str]:
    today = _local_today()
    a, b = _parse_date(start, "from", today - timedelta(days=29)), _parse_date(end, "to", today)
    if a > b:
        raise HTTPException(422, "from 不能晚于 to")
    return a.isoformat(), b.isoformat()


@router.get('/api/expenditure')
def get_expenditure(from_date: str | None = Query(None, alias='from'), to_date: str | None = Query(None, alias='to')):
    with closing(db.connect()) as conn:
        rows = conn.execute('SELECT date,total_kcal,basal_kcal,active_kcal,source,last_sample_at,last_sample_full,note FROM daily_expenditure WHERE date BETWEEN ? AND ? ORDER BY date', _range(from_date, to_date)).fetchall()
        return {'days': [dict(row) for row in rows]}


@router.post('/api/expenditure/import')
async def import_health(file: UploadFile = File(...)):
    started = time.monotonic()
    name = Path(file.filename or '').name
    if Path(name).suffix.lower() not in ('.xml', '.zip'):
        raise HTTPException(400, '请上传 XML 或 ZIP 文件')
    path = None
    try:
        with tempfile.NamedTemporaryFile(delete=False) as temp:
            path = temp.name
            size = 0
            while chunk := await file.read(1024 * 1024):
                size += len(chunk)
                _check_limits(started, size)
                temp.write(chunk)
        return await run_in_threadpool(_import_file, path, name, started)
    finally:
        await file.close()
        if path is not None:
            os.unlink(path)


def _check_limits(started: float, size: int = 0):
    if size > MAX_SIZE:
        raise HTTPException(400, '文件超过 500 MB 上限')
    if time.monotonic() - started > MAX_SECONDS:
        raise HTTPException(400, '导入超过 120 秒，请缩小文件后重试')


class _LimitedReader:
    def __init__(self, source, started):
        self.source, self.started, self.size = source, started, 0

    def read(self, size=-1):
        _check_limits(self.started, self.size)
        data = self.source.read(size)
        self.size += len(data)
        _check_limits(self.started, self.size)
        return data


def _is_system_zip_member(filename: str) -> bool:
    parts = filename.replace('\\', '/').split('/')
    return any(part == '__MACOSX' or part.startswith('._') for part in parts)


def _find_zip_xml(container: zipfile.ZipFile):
    xml_members = []
    for info in container.infolist():
        if info.is_dir() or _is_system_zip_member(info.filename):
            continue
        basename = info.filename.replace('\\', '/').rsplit('/', 1)[-1]
        if not basename.lower().endswith('.xml') or basename.casefold() == 'export_cda.xml':
            continue
        xml_members.append(info)

    if not xml_members:
        raise HTTPException(400, '没找到健康数据 XML（export.xml/导出.xml）')

    standard_names = {'export.xml', '导出.xml'}
    standard_members = [
        info for info in xml_members
        if info.filename.replace('\\', '/').rsplit('/', 1)[-1].casefold() in standard_names
    ]
    if standard_members:
        return standard_members[0], None
    if len(xml_members) == 1:
        return xml_members[0], None

    member = max(xml_members, key=lambda info: info.file_size)
    basename = member.filename.replace('\\', '/').rsplit('/', 1)[-1]
    return member, f'压缩包内有多个 XML，已选择最大的 {basename}'


def _import_file(path: str, name: str, started: float):
    energy = {}
    weights = {}
    skipped_units = 0
    invalid = 0
    types = {'HKQuantityTypeIdentifierActiveEnergyBurned': 'active', 'HKQuantityTypeIdentifierBasalEnergyBurned': 'basal', 'HKQuantityTypeIdentifierBodyMass': 'weight'}
    try:
        with closing(zipfile.ZipFile(path) if name.lower().endswith('.zip') else open(path, 'rb')) as container:
            if isinstance(container, zipfile.ZipFile):
                member, selection_warning = _find_zip_xml(container)
                _check_limits(started, member.file_size)
                source = container.open(member)
            else:
                selection_warning = None
                source = container
            with closing(source):
                context = ET.iterparse(_LimitedReader(source, started), events=('start', 'end'))
                _, root = next(context)
                for event, elem in context:
                    _check_limits(started)
                    if event != 'end' or elem.tag != 'Record':
                        continue
                    kind = types.get(elem.get('type'))
                    if kind:
                        unit = elem.get('unit')
                        if (kind == 'weight' and unit not in ('kg', 'lb')) or (kind != 'weight' and unit != 'kcal'):
                            skipped_units += 1
                        else:
                            try:
                                value = float(elem.get('value', ''))
                                stamp = datetime.strptime(elem.get('startDate', ''), '%Y-%m-%d %H:%M:%S %z').astimezone(ZoneInfo('Asia/Shanghai'))
                                if not math.isfinite(value) or value < 0:
                                    raise ValueError()
                                day = stamp.date().isoformat()
                                if kind == 'weight':
                                    kg = round(value * (0.4536 if unit == 'lb' else 1), 2)
                                    if day not in weights or stamp > weights[day][0]:
                                        weights[day] = (stamp, kg)
                                else:
                                    day_energy = energy.setdefault(day, {'last_sample': None, 'sample_count': 0})
                                    day_energy['sample_count'] += 1
                                    if day_energy['last_sample'] is None or stamp > day_energy['last_sample']:
                                        day_energy['last_sample'] = stamp
                                    bucket = day_energy.setdefault(kind, [0.0, 0.0, False])
                                    bucket[0] += value
                                    if 'watch' in elem.get('sourceName', '').lower():
                                        bucket[1] += value
                                        bucket[2] = True
                            except (ValueError, OverflowError):
                                invalid += 1
                    elem.clear()
                    root.clear()
        warnings = []
        if selection_warning:
            warnings.append(selection_warning)
        if skipped_units:
            warnings.append(f'跳过 {skipped_units} 条不支持的单位记录')
        if invalid:
            warnings.append(f'跳过 {invalid} 条无效记录')
        days = sorted(set(energy) | set(weights))
        imported = skipped = kept = weight_days = 0
        with closing(db.connect()) as conn, conn:
            for day, kinds in sorted(energy.items()):
                row = conn.execute('SELECT source,last_sample_full FROM daily_expenditure WHERE date=?', (day,)).fetchone()
                if row and row['source'] == 'manual':
                    skipped += 1
                    continue
                last_sample_full = kinds['last_sample'].strftime('%Y-%m-%d %H:%M')
                if row and row['last_sample_full'] is not None and last_sample_full <= row['last_sample_full']:
                    kept += 1
                    continue
                def value(kind):
                    bucket = kinds.get(kind, [0, 0, False])
                    return bucket[1] if bucket[2] else bucket[0]
                basal, active = round(value('basal'), 1), round(value('active'), 1)
                last_sample_at = kinds['last_sample'].strftime('%H:%M') if kinds.get('last_sample') else None
                conn.execute("""INSERT INTO daily_expenditure(date,total_kcal,basal_kcal,active_kcal,source,last_sample_at,last_sample_full,sample_count,note)
                    VALUES(?,?,?,?,'apple',?,?,?,'') ON CONFLICT(date) DO UPDATE SET total_kcal=excluded.total_kcal,
                    basal_kcal=excluded.basal_kcal,active_kcal=excluded.active_kcal,source='apple',
                    last_sample_at=excluded.last_sample_at,last_sample_full=excluded.last_sample_full,sample_count=excluded.sample_count,
                    note='',updated_at=datetime('now','localtime')""", (day, round(basal + active, 1), basal, active, last_sample_at, last_sample_full, kinds['sample_count']))
                imported += 1
            for day, (_, kg) in sorted(weights.items()):
                row = conn.execute('SELECT source FROM body_weight WHERE date=?', (day,)).fetchone()
                if row and row['source'] == 'manual':
                    continue
                conn.execute("""INSERT INTO body_weight(date,kg,source) VALUES(?,?,'apple')
                    ON CONFLICT(date) DO UPDATE SET kg=excluded.kg,source='apple',updated_at=datetime('now','localtime')""", (day, kg))
                weight_days += 1
            _check_limits(started)
            if kept:
                warnings.append(f'保留 {kept} 天已有更新数据')
            result = {'days_imported': imported, 'days_skipped': skipped, 'days_kept': kept, 'range_from': days[0] if days else None, 'range_to': days[-1] if days else None, 'warnings': warnings, 'weight_days': weight_days}
            conn.execute('INSERT INTO imports(filename,days_imported,days_skipped,range_from,range_to,warnings) VALUES(?,?,?,?,?,?)', (name, imported, skipped, result['range_from'], result['range_to'], json.dumps(warnings, ensure_ascii=False)))
        return result
    except (ET.ParseError, zipfile.BadZipFile, EOFError, StopIteration, OSError, RuntimeError) as exc:
        raise HTTPException(400, '导出文件无效或无法解析') from exc


@router.put('/api/expenditure/{day}')
def put_expenditure(day: str, payload: ExpenditureIn):
    day = _day(day)
    basal, active = payload.basal_kcal or 0, payload.active_kcal or 0
    total = payload.total_kcal if payload.total_kcal is not None else basal + active
    if not 800 <= total <= 8000:
        raise HTTPException(422, '总消耗必须在 800–8000 kcal 之间')
    with closing(db.connect()) as conn, conn:
        conn.execute("""INSERT INTO daily_expenditure(date,total_kcal,basal_kcal,active_kcal,source,last_sample_at,note)
        VALUES(?,?,?,?, 'manual',?,?) ON CONFLICT(date) DO UPDATE SET total_kcal=excluded.total_kcal,
        basal_kcal=excluded.basal_kcal,active_kcal=excluded.active_kcal,source='manual',
        last_sample_at=excluded.last_sample_at,last_sample_full=NULL,sample_count=NULL,note=excluded.note,updated_at=datetime('now','localtime')""", (day,total,basal,active,payload.last_sample_at,payload.note))
        return dict(conn.execute('SELECT date,total_kcal,basal_kcal,active_kcal,source,last_sample_at,note FROM daily_expenditure WHERE date=?', (day,)).fetchone())


@router.delete('/api/expenditure/{day}', status_code=204)
def delete_expenditure(day: str):
    with closing(db.connect()) as conn, conn:
        conn.execute('DELETE FROM daily_expenditure WHERE date=?', (_day(day),))


@router.get('/api/weight')
def get_weight(from_date: str | None = Query(None, alias='from'), to_date: str | None = Query(None, alias='to')):
    with closing(db.connect()) as conn:
        rows = conn.execute('SELECT date,kg,source FROM body_weight WHERE date BETWEEN ? AND ? ORDER BY date', _range(from_date, to_date)).fetchall()
        return {'days': [{**dict(row), 'kg': round(float(row['kg']), 2)} for row in rows]}


@router.put('/api/weight/{day}')
def put_weight(day: str, payload: WeightIn):
    day = _day(day)
    with closing(db.connect()) as conn, conn:
        conn.execute("""INSERT INTO body_weight(date,kg,source) VALUES(?,?,'manual') ON CONFLICT(date)
        DO UPDATE SET kg=excluded.kg,source='manual',updated_at=datetime('now','localtime')""", (day, round(payload.kg, 2)))
        result = dict(conn.execute('SELECT date,kg,source FROM body_weight WHERE date=?', (day,)).fetchone())
        result['kg'] = round(float(result['kg']), 2)
        return result


@router.delete('/api/weight/{day}', status_code=204)
def delete_weight(day: str):
    with closing(db.connect()) as conn, conn:
        conn.execute('DELETE FROM body_weight WHERE date=?', (_day(day),))


@router.get('/api/imports')
def get_imports(limit: int = Query(10, ge=1, le=100)):
    with closing(db.connect()) as conn:
        rows = conn.execute('SELECT filename,imported_at,days_imported,days_skipped,range_from,range_to,warnings FROM imports ORDER BY id DESC LIMIT ?', (limit,)).fetchall()
        items = [{**dict(row), 'warnings': json.loads(row['warnings'] or '[]')} for row in rows]
        return {'items': items, 'imports': items}


@router.delete('/api/imports', dependencies=[Depends(require_user)])
def clear_imports():
    with closing(db.connect()) as conn, conn:
        # 仅清除 imports 日志；绝不级联删除 daily_expenditure 或 body_weight 数据。
        cleared = conn.execute('DELETE FROM imports').rowcount
        return {'cleared': cleared}


@router.delete('/api/imports/{import_id}', status_code=204, dependencies=[Depends(require_user)])
def delete_import(import_id: int):
    with closing(db.connect()) as conn, conn:
        # 单条删除也只操作 imports；绝不级联删除 daily_expenditure 或 body_weight 数据。
        deleted = conn.execute('DELETE FROM imports WHERE id=?', (import_id,)).rowcount
        if not deleted:
            raise HTTPException(404, '导入记录不存在')
