"""餐食上传、识别、编辑、删除与媒体路由。"""

import json
import logging
import time
import os
import re
import threading
from datetime import datetime
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Any

from fastapi import APIRouter, BackgroundTasks, Depends, File, Form, HTTPException, UploadFile
from fastapi.responses import FileResponse

from app import db
from app.auth import require_user
from app.schemas import ItemIn, ItemOut, MealOut, MealPatch, QuickMeal, QuickItem, PhotoRole, PhotoOut
from app.services import nutrition, rough, storage, vision


router = APIRouter(tags=["餐食"])
SLOTS = {"breakfast", "lunch", "dinner", "snack"}
_vision_lock = threading.Lock()
logger = logging.getLogger("uvicorn.error")
MEDIA_EXTENSIONS = {".jpg", ".jpeg", ".png", ".webp", ".heic"}


class MealItemResponse(ItemOut):
    matched: bool


class PhotoResponse(PhotoOut):
    attempts: int
    pending_seconds: int | None = None


class MealResponse(MealOut):
    photos: list[PhotoResponse] = []
    photo_url: str | None = None
    thumb_url: str | None = None
    totals: dict[str, float]
    items: list[MealItemResponse]


def _parse_datetime(value: str | None) -> datetime:
    if not value:
        return datetime.now()
    try:
        return datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError as exc:
        raise HTTPException(status_code=422, detail="eaten_at 必须是 ISO8601 时间") from exc


def _slot_for(when: datetime, slot: str | None) -> str:
    if slot is not None:
        if slot not in SLOTS:
            raise HTTPException(status_code=422, detail="slot 必须是 breakfast/lunch/dinner/snack")
        return slot
    current = when.timetz().replace(tzinfo=None)
    if current < datetime.strptime("05:00", "%H:%M").time():
        return "snack"
    if (
        current >= datetime.strptime("05:00", "%H:%M").time()
        and current < datetime.strptime("10:30", "%H:%M").time()
    ):
        return "breakfast"
    if current < datetime.strptime("15:00", "%H:%M").time():
        return "lunch"
    if current < datetime.strptime("21:30", "%H:%M").time():
        return "dinner"
    return "snack"


def _number(value: Any, default: float = 0.0) -> float:
    try:
        return float(value) if value is not None else default
    except (TypeError, ValueError):
        return default


def _meal_items(conn: Any, meal_id: int) -> list[Any]:
    has_pantry_column = any(row[1] == "pantry_id" for row in conn.execute("PRAGMA table_info(items)"))
    pantry_source = "COALESCE(items.pantry_id, pantry.id)" if has_pantry_column else "pantry.id"
    pantry_prefix = "substr(items.name_raw, 1, length('__pantry__:' || pantry.id || ':')) = '__pantry__:' || pantry.id || ':'"
    pantry_join = (
        f"items.pantry_id = pantry.id OR (items.pantry_id IS NULL AND {pantry_prefix})"
        if has_pantry_column else pantry_prefix
    )
    return conn.execute(
        f"""SELECT items.*, COALESCE(foods.category, pantry.category, '') AS category,
                  pantry.photo_key AS pantry_photo_key, {pantry_source} AS resolved_pantry_id,
                  COALESCE(items.override_per100_kcal, foods.kcal100, pantry.kcal100, rough_food.kcal100, items.rough_per100_kcal) AS basis_kcal,
                  COALESCE(items.override_per100_protein, foods.protein100, pantry.protein100, rough_food.protein100, items.rough_per100_protein) AS basis_protein,
                  COALESCE(items.override_per100_fat, foods.fat100, pantry.fat100, rough_food.fat100, items.rough_per100_fat) AS basis_fat,
                  COALESCE(items.override_per100_carb, foods.carb100, pantry.carb100, rough_food.carb100, items.rough_per100_carb) AS basis_carb
           FROM items LEFT JOIN foods ON foods.id=items.food_id
           LEFT JOIN pantry ON {pantry_join}
           LEFT JOIN foods AS rough_food ON rough_food.id=items.rough_match_food_id AND items.rough=1
           WHERE items.meal_id=? ORDER BY items.id""",
        (meal_id,),
    ).fetchall()


def _meal_dict(conn: Any, row: Any, item_rows: list[Any]) -> dict[str, Any]:
    items = [dict(item) for item in item_rows]
    photos = _photos(conn, row["id"])
    representative = _representative(conn, row["id"])
    sources = {}
    for item in items:
        if item.get("source_photo_id") is not None:
            sources.setdefault(item["name_norm"], set()).add(item["source_photo_id"])
    for item in items:
        item["possible_duplicate"] = (
            item.get("source_photo_id") is not None and len(sources.get(item["name_norm"], ())) > 1
        )
        basis = {key: item.pop("basis_" + key) for key in ("kcal", "protein", "fat", "carb")}
        pantry_match = re.match(r"^__pantry__:(\d+):", item["name_raw"] or "")
        pantry_id = item.pop("resolved_pantry_id")
        if pantry_id is None and pantry_match:
            pantry_id = int(pantry_match.group(1))
        item["pantry_id"] = pantry_id
        item["hasPer100"] = bool(item.get("food_id") is not None or pantry_id is not None or item.get("rough"))
        item["per100"] = {k: _number(v) for k, v in basis.items()} if item["hasPer100"] else None
        photo_key = item.pop("pantry_photo_key", None)
        item["thumb_url"] = "/api/media/" + str(photo_key).lstrip("/") if photo_key else None
        if re.match(r"^__pantry__:\d+:", item["name_raw"]):
            item["name_raw"] = item["name_raw"].split(":", 2)[2]
        item["per100_override"] = item["per100"] if item.get("override_per100_kcal") is not None else None
        item["manual"] = 0 if item["hasPer100"] else int(item["manual"] or 0)
        item["matched"] = (
            item["food_id"] is not None or pantry_id is not None or bool(item["manual"]) or bool(item["is_oil"])
        )
        item["name"] = item["name_norm"]
    summary = {
        "kcal": sum(_number(item["kcal"]) for item in items),
        "protein": sum(_number(item["protein"]) for item in items),
        "fat": sum(_number(item["fat"]) for item in items),
        "carb": sum(_number(item["carb"]) for item in items),
    }
    return {
        "id": row["id"],
        "status": row["status"],
        "eaten_at": row["eaten_at"],
        "slot": row["slot"],
        "photo_key": representative["photo_key"] if representative else None,
        "thumb_key": representative["thumb_key"] if representative else None,
        "photo_url": storage.media_url(representative["photo_key"]) if representative else None,
        "thumb_url": storage.media_url(representative["thumb_key"])
        if representative and representative["thumb_key"]
        else None,
        "photos": photos,
        "note": row["note"] or "",
        "oil_mode": row["oil_mode"],
        "est_kcal": row["est_kcal"],
        "est_kcal_low": row["est_kcal_low"],
        "est_kcal_high": row["est_kcal_high"],
        "est_protein": row["est_protein"],
        "items": items,
        "summary": summary,
        "totals": summary,
    }


def _get_active_meal(conn: Any, meal_id: int) -> Any:
    row = conn.execute(
        "SELECT * FROM meals WHERE id=? AND deleted_at IS NULL", (meal_id,)
    ).fetchone()
    if row is None:
        raise HTTPException(status_code=404, detail="餐食不存在")
    return row


@router.get("/api/foods/{food_id}/nutrition", dependencies=[Depends(require_user)])
async def food_nutrition(food_id: int) -> dict[str, float]:
    conn = db.connect()
    try:
        food = conn.execute("SELECT fat100, carb100 FROM foods WHERE id=?", (food_id,)).fetchone()
        if food is None:
            raise HTTPException(status_code=404, detail="食物不存在")
        return {"fat100": food["fat100"], "carb100": food["carb100"]}
    finally:
        conn.close()


def _representative(conn, meal_id):
    return conn.execute(
        """SELECT * FROM meal_photos WHERE meal_id=? AND deleted_at IS NULL
        ORDER BY CASE role WHEN 'recognize' THEN 0 ELSE 1 END, position LIMIT 1""",
        (meal_id,),
    ).fetchone()


def _pending_seconds(row, field="pending_since"):
    value = row[field] or row["created_at"]
    try:
        since = datetime.fromisoformat(value.replace("Z", "+00:00"))
        return max(0, int((datetime.now(since.tzinfo) - since).total_seconds()))
    except (ValueError, TypeError):
        logger.warning("照片 %s pending 时间无效: %s", row["id"], value)
        return 180


def watchdog_scan():
    """原子领取超时任务，提交后再启动识别线程。"""
    conn = db.connect()
    queued = []
    try:
        with conn:
            conn.execute("BEGIN IMMEDIATE")
            rows = conn.execute("SELECT * FROM meal_photos WHERE status='pending' AND role='recognize' AND deleted_at IS NULL").fetchall()
            for row in rows:
                if not row["processing_at"] or _pending_seconds(row, "processing_at") < 180:
                    continue
                if row["attempts"] < 2:
                    conn.execute("UPDATE meal_photos SET attempts=attempts+1,pending_since=datetime('now','localtime'),processing_at=NULL,error='' WHERE id=?", (row["id"],))
                    queued.append(row["id"])
                    logger.warning("重新入队照片 %s", row["id"])
                else:
                    conn.execute("UPDATE meal_photos SET status='failed',processing_at=NULL,error='超时未完成，可重试' WHERE id=?", (row["id"],))
                    _status(conn, row["meal_id"])
                    logger.warning("识别超时照片 %s，已标记失败", row["id"])
    finally:
        conn.close()
    for photo_id in queued:
        threading.Thread(target=_process_photo, args=(photo_id,), daemon=True).start()


def start_watchdog():
    stop = threading.Event()
    def run():
        while not stop.wait(30):
            try:
                watchdog_scan()
            except Exception:
                logger.exception("照片看门狗扫描失败")
    threading.Thread(target=run, name="photo-watchdog", daemon=True).start()
    return stop


def _photos(conn, meal_id):
    rows = conn.execute(
        "SELECT * FROM meal_photos WHERE meal_id=? AND deleted_at IS NULL ORDER BY position",
        (meal_id,),
    ).fetchall()
    return [
        {
            "id": r["id"],
            "attempts": r["attempts"],
            "pending_seconds": _pending_seconds(r) if r["status"] == "pending" else None,
            "processing_at": r["processing_at"],
            "processing_seconds": _pending_seconds(r, "processing_at") if r["processing_at"] else None,
            "winning_variant": r["winning_variant"],
            "view_url": storage.media_url(storage.view_key(r["photo_key"])),
            "photo_url": storage.media_url(r["photo_key"]),
            "thumb_url": storage.media_url(r["thumb_key"]) if r["thumb_key"] else None,
            **{
                k: r[k]
                for k in (
                    "position",
                    "role",
                    "status",
                    "result_count",
                    "contribution_kcal",
                    "error",
                )
            },
        }
        for r in rows
    ]


def _status(conn, meal_id):
    states = [
        r[0]
        for r in conn.execute(
            "SELECT status FROM meal_photos WHERE meal_id=? AND role='recognize' AND deleted_at IS NULL",
            (meal_id,),
        )
    ]
    status = (
        "ready"
        if "ready" in states or not states
        else "pending"
        if "pending" in states
        else "failed"
    )
    conn.execute("UPDATE meals SET status=? WHERE id=?", (status, meal_id))


def recover_interrupted():
    conn = db.connect()
    queued = []
    try:
        with conn:
            conn.execute("UPDATE meal_photos SET processing_at=NULL WHERE processing_at IS NOT NULL")
            ids = [
                r[0]
                for r in conn.execute(
                    "SELECT DISTINCT meal_id FROM meal_photos WHERE status='pending' AND deleted_at IS NULL AND created_at < datetime('now','localtime','-5 minutes')"
                )
            ]
            conn.execute(
                "UPDATE meal_photos SET status='failed', error='重启中断，可重试' WHERE status='pending' AND created_at < datetime('now','localtime','-5 minutes')"
            )
            for meal_id in ids:
                _status(conn, meal_id)
            queued = [r[0] for r in conn.execute("SELECT id FROM meal_photos WHERE status='pending' AND role='recognize' AND deleted_at IS NULL")]
    finally:
        conn.close()
    for photo_id in queued:
        threading.Thread(target=_process_photo, args=(photo_id,), daemon=True).start()


def _recalculate(conn, meal_id, *, bounds_only=False):
    if bounds_only:
        total = conn.execute("SELECT est_kcal FROM meals WHERE id=?", (meal_id,)).fetchone()[0]
        rows = conn.execute("SELECT * FROM items WHERE meal_id=?", (meal_id,)).fetchall()
        low, high = nutrition.kcal_bounds(total, rows)
        conn.execute("UPDATE meals SET est_kcal_low=?,est_kcal_high=? WHERE id=?", (low, high, meal_id))
        return
    mode = conn.execute("SELECT oil_mode FROM meals WHERE id=?", (meal_id,)).fetchone()[0]
    if mode == "auto":
        conn.execute(
            "DELETE FROM items WHERE meal_id=? AND is_oil=1 AND source_photo_id IS NULL", (meal_id,)
        )
        existing = [
            dict(r) for r in conn.execute("SELECT * FROM items WHERE meal_id=?", (meal_id,))
        ]
        derived = nutrition.derive_oil(conn, existing, "auto")
        for item in derived[len(existing) :]:
            _insert_item(conn, meal_id, item, None)
    rows = conn.execute("SELECT * FROM items WHERE meal_id=?", (meal_id,)).fetchall()
    total = sum(r["kcal"] for r in rows)
    low, high = nutrition.kcal_bounds(total, rows)
    conn.execute(
        "UPDATE meals SET est_kcal=?,est_kcal_low=?,est_kcal_high=?,est_protein=? WHERE id=?",
        (
            total,
            low,
            high,
            sum(r["protein"] for r in rows),
            meal_id,
        ),
    )


def _insert_item(conn, meal_id, item, photo_id):
    raw = str(item.get("name_raw") or item.get("name") or "未命名")
    conn.execute(
        """INSERT INTO items (meal_id,food_id,name_raw,name_norm,grams,method,kcal,protein,fat,carb,is_oil,confidence,rough,rough_category,rough_match_food_id,rough_match_name,rough_per100_kcal,rough_per100_protein,rough_per100_fat,rough_per100_carb,user_edited,source_photo_id)
        VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,0,?)""",
        (
            meal_id,
            item.get("food_id"),
            raw,
            str(item.get("name_norm") or item.get("name") or raw),
            _number(item.get("grams")),
            str(item.get("method") or ""),
            *[_number(item.get(k)) for k in ("kcal", "protein", "fat", "carb")],
            int(bool(item.get("is_oil"))),
            _number(item.get("confidence")),
            int(bool(item.get("rough"))),
            item.get("category") if item.get("rough") else None,
            item.get("rough_match_food_id") if item.get("rough") else None,
            item.get("rough_match_name") if item.get("rough") else None,
            *[(item.get("per100") or rough.per100(raw, item.get("method") or "", item.get("category"))).get(k) if item.get("rough") else None for k in ("kcal", "protein", "fat", "carb")],
            photo_id,
        ),
    )


def _process_photo(photo_id):
    lock_started = time.monotonic()
    with _vision_lock:
        waited = time.monotonic() - lock_started
        if waited > 5:
            logger.warning("等待识别锁 %.1fs", waited)
        conn = db.connect()
        photo = None
        cleanup_raw = False
        try:
            with conn:
                conn.execute("BEGIN IMMEDIATE")
                photo = conn.execute(
                    "SELECT * FROM meal_photos WHERE id=? AND role='recognize' AND status='pending' AND deleted_at IS NULL",
                    (photo_id,),
                ).fetchone()
                if photo is None:
                    return
                conn.execute("UPDATE meal_photos SET processing_at=datetime('now','localtime') WHERE id=?", (photo_id,))
            started = time.monotonic()
            logger.info("识别开始 photo=%s meal=%s attempt=%s", photo_id, photo["meal_id"], photo["attempts"])
            try:
                key = photo["photo_key"]
                base = storage.vlm_path(key)
                original = storage.raw_path(key)
                archived = storage.photo_path(storage.view_key(key))
                source = original.read_bytes() if original.exists() else (archived.read_bytes() if archived != storage.photo_path(key) else None)
                raw = None
                with TemporaryDirectory() as temporary:
                    for attempt, (size, quality) in enumerate(((storage.VLM_SIZE, storage.VLM_QUALITY), (1280, 92), (896, 95)), 1):
                        variant = f"{size}q{quality}" if attempt > 1 or original.exists() else "stored_vlm"
                        path = base if attempt == 1 else Path(temporary) / f"{variant}.jpg"
                        if attempt > 1:
                            if source is None:
                                raise storage.StorageError("缺少原始上传和归档图，无法生成重试图")
                            storage.encode_vlm(source, path, size, quality)
                        attempt_started = time.monotonic()
                        try:
                            raw = vision.estimate(path)
                            if isinstance(raw, str):
                                raw = json.loads(raw)
                            raw = raw if isinstance(raw, dict) else {"items": raw}
                        except vision.VisionError as exc:
                            if str(exc) != "模型没有识别出食物":
                                logger.warning("photo=%s attempt=%s variant=%s error=%s 用时=%.1fs", photo_id, attempt, variant, exc, time.monotonic()-attempt_started)
                                raise
                            raw = {"items": []}
                        except Exception:
                            logger.exception("photo=%s attempt=%s variant=%s 用时=%.1fs", photo_id, attempt, variant, time.monotonic()-attempt_started)
                            raise
                        count = len(raw.get("items", []))
                        logger.info("photo=%s attempt=%s variant=%s size=%s q=%s %s items=%s 用时=%.1fs", photo_id, attempt, variant, size, quality, "ok" if count else "empty", count, time.monotonic()-attempt_started)
                        if count:
                            break
                    if not raw.get("items"):
                        raise vision.VisionError("模型没有识别出食物")
                computed = nutrition.compute_items(conn, raw.get("items", []))
                items = computed.get("items", []) if isinstance(computed, dict) else computed
                items = [item for item in items if not item.get("is_oil")]
                with conn:
                    conn.execute("BEGIN IMMEDIATE")
                    current = conn.execute(
                        "SELECT * FROM meal_photos WHERE id=? AND role='recognize' AND status='pending' AND deleted_at IS NULL",
                        (photo_id,),
                    ).fetchone()
                    if current is None or current["attempts"] != photo["attempts"] or current["pending_since"] != photo["pending_since"]:
                        return
                    for item in items:
                        _insert_item(conn, photo["meal_id"], item, photo_id)
                    conn.execute(
                        "UPDATE meal_photos SET status='ready',result_count=?,contribution_kcal=?,error='',processing_at=NULL,winning_variant=? WHERE id=?",
                        (len(items), sum(_number(i.get("kcal")) for i in items), variant, photo_id),
                    )
                    _recalculate(conn, photo["meal_id"])
                    _status(conn, photo["meal_id"])
                    cleanup_raw = True
                logger.info("识别完成 photo=%s 用时=%.1fs items=%s kcal=%g", photo_id, time.monotonic()-started, len(items), sum(_number(i.get("kcal")) for i in items))
            except Exception as exc:
                with conn:
                    updated = conn.execute(
                        "UPDATE meal_photos SET status='failed',error=?,processing_at=NULL WHERE id=? AND role='recognize' AND status='pending' AND deleted_at IS NULL AND attempts=? AND pending_since IS ?",
                        (str(exc)[:200] or "识别失败", photo_id, photo["attempts"], photo["pending_since"]),
                    )
                    _status(conn, photo["meal_id"])
                    cleanup_raw = bool(updated.rowcount)
                logger.info("识别失败 photo=%s 用时=%.1fs error=%s", photo_id, time.monotonic()-started, str(exc)[:200] or "识别失败")
        finally:
            if photo is not None and cleanup_raw:
                storage.raw_path(photo["photo_key"]).unlink(missing_ok=True)
            conn.close()


def _process_meal(meal_id, photo_key):
    conn = db.connect()
    try:
        row = conn.execute(
            "SELECT id FROM meal_photos WHERE meal_id=? AND photo_key=? AND deleted_at IS NULL ORDER BY position LIMIT 1",
            (meal_id, photo_key),
        ).fetchone()
    finally:
        conn.close()
    if row:
        _process_photo(row["id"])


@router.post("/api/meals")
async def create_meal(
    background_tasks: BackgroundTasks,
    photo: UploadFile = File(...),
    eaten_at: str | None = Form(None),
    slot: str | None = Form(None),
) -> dict[str, Any]:
    """保存上传图片并异步创建餐食识别任务。"""
    when = _parse_datetime(eaten_at)
    selected_slot = _slot_for(when, slot)
    data = await photo.read()
    try:
        photo_key, thumb_key = storage.save_upload(data, when)
    except storage.StorageError as exc:
        raise HTTPException(422, str(exc)) from exc
    conn = db.connect()
    try:
        with conn:
            cursor = conn.execute(
                """INSERT INTO meals (eaten_at, slot, photo_key, thumb_key, status)
                   VALUES (?, ?, ?, ?, 'pending')""",
                (when.isoformat(), selected_slot, photo_key, thumb_key),
            )
            meal_id = cursor.lastrowid
            conn.execute(
                "INSERT INTO meal_photos (meal_id,photo_key,thumb_key,position,pending_since) VALUES (?,?,?,0,datetime('now','localtime'))",
                (meal_id, photo_key, thumb_key),
            )
    finally:
        conn.close()
    background_tasks.add_task(_process_meal, meal_id, photo_key)
    return {"id": meal_id, "status": "pending"}


def _write_items(conn, meal_id, sources, oil_mode, preserve_existing=False):
    oil_row = conn.execute("SELECT id FROM foods WHERE name=?", ("花生油",)).fetchone()
    oil_id = oil_row["id"] if oil_row else None

    def is_oil(raw):
        return bool(raw.get("is_oil") or (oil_id is not None and raw.get("food_id") == oil_id))

    replacement = []
    for item in sources:
        raw = item if isinstance(item, dict) else item.model_dump()
        if is_oil(raw):
            if raw.get("food_id") is not None:
                basis = conn.execute("SELECT * FROM foods WHERE id=?", (raw["food_id"],)).fetchone()
                if basis is not None:
                    raw = {**raw, "name_raw": raw.get("name_raw") or raw.get("name") or basis["name"], "name_norm": raw.get("name_norm") or basis["name"], **{k: _number(raw.get("grams")) * _number(basis[k + "100"]) / 100 for k in ("kcal", "protein", "fat", "carb")}}
            if oil_mode == "manual" or not preserve_existing:
                replacement.append(
                    {
                        **raw,
                        "is_oil": True,
                        "name_raw": (f"__pantry__:{raw['pantry_id']}:{raw.get('name_raw') or raw.get('name') or '烹调油'}" if raw.get("pantry_id") else raw.get("name_raw") or raw.get("name") or "烹调油"),
                        "name_norm": raw.get("name_norm")
                        or raw.get("name_raw")
                        or raw.get("name")
                        or "烹调油",
                        "method": raw.get("method") or "",
                        **{
                            key: _number(raw.get(key))
                            for key in (
                                "grams",
                                "kcal",
                                "protein",
                                "fat",
                                "carb",
                                "confidence",
                            )
                        },
                        "manual": bool(raw.get("manual")),
                        "rough": bool(raw.get("rough")),
                    }
                )
            if not preserve_existing:
                oil_mode = "manual"
            continue
        if preserve_existing:
            replacement.append(raw)
            continue
        food_id = raw.get("food_id")
        food = (
            conn.execute("SELECT * FROM foods WHERE id=?", (food_id,)).fetchone()
            if food_id
            else None
        )
        grams = _number(raw.get("grams"))
        pantry_id = raw.get("pantry_id")
        if pantry_id is None:
            match = re.match(r"^__pantry__:(\d+):", raw.get("name_raw") or "")
            pantry_id = int(match.group(1)) if match else None
        pantry = conn.execute("SELECT * FROM pantry WHERE id=?", (pantry_id,)).fetchone() if pantry_id else None
        basis = food or pantry
        name_raw = str(raw.get("name_raw") or raw.get("name") or (basis["name"] if basis else "未命名"))
        if re.match(r"^__pantry__:\d+:", name_raw):
            name_raw = name_raw.split(":", 2)[2]
        name_norm = str(raw.get("name_norm") or name_raw)
        if food is not None:
            name_norm = food["name"]
        override = raw.get("per100_override") if (basis is not None or raw.get("rough")) else None
        if override is None and raw.get("override_per100_kcal") is not None:
            override = {k: raw.get("override_per100_" + k) for k in ("kcal", "protein", "fat", "carb")}
        if basis is not None:
            kcal, protein, fat, carb = (grams * _number(basis[k + "100"]) / 100 for k in ("kcal", "protein", "fat", "carb"))
        else:
            kcal, protein, fat, carb = (_number(raw.get(k)) for k in ("kcal", "protein", "fat", "carb"))
        rough_match = rough.match_seed(conn, name_raw) if raw.get("rough") and basis is None else None
        previous = conn.execute("SELECT * FROM items WHERE id=? AND meal_id=?", (raw.get("id"), meal_id)).fetchone() if raw.get("id") else None
        rough_basis = (dict((k, previous["rough_per100_" + k]) for k in ("kcal", "protein", "fat", "carb"))
                       if previous and previous["rough"] and previous["rough_per100_kcal"] is not None
                       else rough.per100(name_raw, raw.get("method") or "", raw.get("rough_category")))
        if rough_match:
            match_food = conn.execute("SELECT * FROM foods WHERE id=?", (rough_match["id"],)).fetchone()
            kcal, protein, fat, carb = (grams * _number(match_food[k + "100"]) / 100 for k in ("kcal", "protein", "fat", "carb"))
        elif raw.get("rough") and basis is None:
            kcal, protein, fat, carb = (grams * rough_basis[k] / 100 for k in ("kcal", "protein", "fat", "carb"))
        if override is not None:
            kcal, protein, fat, carb = (grams * _number(override.get(k)) / 100 for k in ("kcal", "protein", "fat", "carb"))
        replacement.append(
            {
                **{f"override_per100_{k}": _number(override.get(k)) if override is not None else None for k in ("kcal", "protein", "fat", "carb")},
                **{f"rough_per100_{k}": rough_basis[k] if raw.get("rough") and basis is None else None for k in ("kcal", "protein", "fat", "carb")},
                "rough_match_food_id": rough_match["id"] if rough_match else None,
                "rough_match_name": rough_match["name"] if rough_match else None,
                "food_id": food_id,
                "name_raw": f"__pantry__:{pantry_id}:{name_raw}"
                if pantry_id
                else name_raw,
                "name_norm": name_norm,
                "grams": grams,
                "method": str(raw.get("method") or ""),
                "kcal": kcal,
                "protein": protein,
                "fat": fat,
                "carb": carb,
                "confidence": _number(raw.get("confidence")),
                "is_oil": False,
                "manual": bool(raw.get("manual")) if not (food_id is not None or pantry_id is not None or raw.get("rough")) else False,
                "user_edited": int(bool(raw.get("user_edited"))),
                "rough": bool(raw.get("rough") and basis is None),
                "rough_category": raw.get("rough_category") if raw.get("rough") and basis is None else None,
                "source_photo_id": raw.get("source_photo_id"),
                "no_auto_oil": bool(raw.get("no_auto_oil")),
            }
        )
    replacement = nutrition.derive_oil(conn, replacement, oil_mode)
    with conn:
        conn.execute("DELETE FROM items WHERE meal_id=?", (meal_id,))
        conn.executemany(
            """INSERT INTO items
            (meal_id, food_id, name_raw, name_norm, grams, method, kcal, protein,
             fat, carb, confidence, is_oil, manual, rough, rough_category, rough_match_food_id, rough_match_name, rough_per100_kcal, rough_per100_protein, rough_per100_fat, rough_per100_carb, source_photo_id, user_edited, override_per100_kcal, override_per100_protein, override_per100_fat, override_per100_carb)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            [
                (
                    meal_id,
                    *(
                        (int(bool(item.get(key))) if key == "user_edited" else item.get(key))
                        for key in (
                            "food_id",
                            "name_raw",
                            "name_norm",
                            "grams",
                            "method",
                            "kcal",
                            "protein",
                            "fat",
                            "carb",
                            "confidence",
                            "is_oil",
                            "manual",
                            "rough",
                            "rough_category",
                            "rough_match_food_id",
                            "rough_match_name",
                            "rough_per100_kcal",
                            "rough_per100_protein",
                            "rough_per100_fat",
                            "rough_per100_carb",
                            "source_photo_id",
                            "user_edited",
                            "override_per100_kcal", "override_per100_protein", "override_per100_fat", "override_per100_carb",
                        )
                    ),
                )
                for item in replacement
            ],
        )


@router.post("/api/meals/voice", dependencies=[Depends(require_user)])
async def voice_meal(audio: UploadFile = File(...), eaten_at: str | None = Form(None)):
    import httpx
    from app.services import voice_meal as voice
    from app.services.food_aliases import match_voice_food, normalize_voice_name
    data = await audio.read(20 * 1024 * 1024 + 1)
    if not data or len(data) > 20 * 1024 * 1024:
        raise HTTPException(422, "录音为空或过大")
    try:
        async with httpx.AsyncClient(timeout=45, trust_env=False) as client:
            result = await client.post(os.environ.get("STT_URL", "http://host.docker.internal:8791") + "/transcribe", files={"audio": (audio.filename or "voice.webm", data, audio.content_type or "audio/webm")})
            result.raise_for_status()
            text = result.json()["text"].strip()
        if not text:
            raise ValueError("没有听到语音")
        conn = db.connect()
        try:
            pantry = [dict(row) for row in conn.execute("SELECT id,name,alias FROM pantry")]
            parsed = await voice.parse(voice.normalize_transcript(text), pantry)
            items = []
            warnings = []
            filtered = []
            for item in parsed["items"]:
                raw_name = str(item.get("name") or "").strip()
                if len(raw_name) <= 1 or raw_name.isdigit() or raw_name in {"加你的", "佐的", "计算一下", "这个", "那个", "差不多", "还有", "吃了", "喝的"}:
                    continue
                name = normalize_voice_name(raw_name, conn)
                if len(name) <= 1 or name.isdigit():
                    continue
                if len(name) > 8 and match_voice_food(conn, name)[1] < 0.75:
                    warning = f"忽略疑似识别噪声「{raw_name}」"
                    warnings.append(warning)
                    logger.warning(warning)
                    continue
                item["name"] = name
                filtered.append(item)
                grams = float(item.get("grams") or 100)
                if not name or not 0 < grams <= 10000:
                    raise ValueError("食物或份量无效")
                raw_method = str(item.get("method") or "").strip()
                method = raw_method if raw_method in {"蒸", "煮", "炒", "煎", "炸", "烤", "生"} and raw_method in text else "其他"
                no_auto_oil = method == "其他"
                record = None
                if item.get("source") == "pantry":
                    query = nutrition.normalize_name(normalize_voice_name(name))
                    for candidate in conn.execute("SELECT * FROM pantry ORDER BY id"):
                        names = [candidate["name"], *re.split(r"[|,，、;；]", candidate["alias"] or "")]
                        if query and any(nutrition.normalize_name(value) == query for value in names):
                            record = candidate
                            break
                    # 口语里常说"虾仁"，储藏库里存的是"大虾仁"：允许单边包含匹配，取名称含查询词的那一条。
                    if not record and query:
                        for candidate in conn.execute("SELECT * FROM pantry ORDER BY id"):
                            names = [candidate["name"], *re.split(r"[|,，、;；]", candidate["alias"] or "")]
                            if any(query in nutrition.normalize_name(v) or nutrition.normalize_name(v) in query for v in names if v):
                                record = candidate
                                break
                    if record:
                        item["pantry_id"] = record["id"]
                        items.append({"pantry_id": record["id"], "name_raw": record["name"], "grams": grams, "method": method, "confidence": 1.0, "no_auto_oil": no_auto_oil})
                        continue
                    item.pop("pantry_id", None)
                    warnings.append(f"储藏库里没有「{name}」")
                food, score, how, label = match_voice_food(conn, name)
                if food is not None and score >= 0.75:
                    items.append({"food_id": food["id"], "name_raw": name, "grams": grams, "method": method, "confidence": score, "no_auto_oil": no_auto_oil})
                else:
                    estimate = rough.estimate(name, grams, method, conn)
                    items.append({"name_raw": name, "grams": grams, "method": method,
                                  "rough": True, "rough_category": estimate["category"], "no_auto_oil": no_auto_oil})
            parsed["items"] = filtered
            if not items:
                raise ValueError("未识别到食物")
            when = _parse_datetime(eaten_at) or datetime.now()
            with conn:
                cursor = conn.execute(
                    "INSERT INTO meals (eaten_at, slot, note, status) VALUES (?, ?, ?, 'confirmed')",
                    (when.isoformat(), _slot_for(when, None), "语音转写：" + text),
                )
                meal_id = cursor.lastrowid
                _write_items(conn, meal_id, items, "auto")
                _recalculate(conn, meal_id)
                meal = _meal_dict(conn, _get_active_meal(conn, meal_id), _meal_items(conn, meal_id))
        finally:
            conn.close()
        return {"meal_id": meal["id"], "text": text, "parsed": parsed["items"], "items": meal["items"], "warnings": warnings}
    except (httpx.HTTPError, ValueError, KeyError, TypeError) as exc:
        logger.warning("语音识别失败: %s", exc)
        raise HTTPException(503, "语音识别失败，请检查本地服务后重试") from exc


@router.get("/api/meals")
async def list_meals() -> list[MealResponse]:
    conn = db.connect()
    try:
        rows = conn.execute(
            "SELECT * FROM meals WHERE deleted_at IS NULL ORDER BY eaten_at DESC"
        ).fetchall()
        return [_meal_dict(conn, row, _meal_items(conn, row["id"])) for row in rows]
    finally:
        conn.close()


@router.post("/api/meals/quick", dependencies=[Depends(require_user)])
async def quick_meal(payload: QuickMeal) -> MealResponse:
    when = payload.eaten_at or datetime.now()
    selected_slot = _slot_for(when, payload.slot)
    conn = db.connect()
    try:
        with conn:
            cursor = conn.execute(
                "INSERT INTO meals (eaten_at, slot, note, status) VALUES (?, ?, ?, 'confirmed')",
                (when.isoformat(), selected_slot, payload.note),
            )
            meal_id = cursor.lastrowid
            for item in payload.items:
                record = None
                food_id = None
                if item.pantry_id is not None:
                    record = conn.execute(
                        "SELECT * FROM pantry WHERE id=?", (item.pantry_id,)
                    ).fetchone()
                    if record is None:
                        raise HTTPException(404, "储藏库条目不存在")
                elif item.food_id is not None:
                    record = conn.execute(
                        "SELECT * FROM foods WHERE id=?", (item.food_id,)
                    ).fetchone()
                    if record is None:
                        raise HTTPException(404, "食物不存在")
                    food_id = item.food_id
                if record is not None:
                    name = record["name"]
                    nutrients = [
                        item.grams * (record[key] or 0) / 100
                        for key in ("kcal100", "protein100", "fat100", "carb100")
                    ]
                else:
                    nutrients = [item.kcal, item.protein, item.fat, item.carb]
                    if any(value is None for value in nutrients):
                        raise HTTPException(422, "手动条目需要全部营养数值")
                    name = item.name or "未命名"
                conn.execute(
                    """INSERT INTO items (meal_id, food_id, name_raw, name_norm, grams,
                       kcal, protein, fat, carb, method, is_oil, confidence, user_edited, manual)
                       VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 1, ?, ?)""",
                    (
                        meal_id,
                        food_id,
                        f"__pantry__:{item.pantry_id}:{name}"
                        if item.pantry_id is not None
                        else name,
                        name,
                        item.grams,
                        *nutrients,
                        item.method,
                        int(item.is_oil),
                        int(record is None),
                        int(record is None),
                    ),
                )
            rows = _meal_items(conn, meal_id)
            total = sum(row["kcal"] for row in rows)
            protein = sum(row["protein"] for row in rows)
            low, high = nutrition.kcal_bounds(total, rows)
            conn.execute(
                "UPDATE meals SET est_kcal=?, est_kcal_low=?, est_kcal_high=?, est_protein=? WHERE id=?",
                (total, low, high, protein, meal_id),
            )
        return _meal_dict(conn, _get_active_meal(conn, meal_id), rows)
    finally:
        conn.close()


def _roles(value, count):
    try:
        roles = json.loads(value) if value is not None else ["recognize"] * count
    except (ValueError, TypeError):
        raise HTTPException(422, "roles 必须是 JSON 字符串数组")
    if (
        not isinstance(roles, list)
        or len(roles) != count
        or any(r not in ("recognize", "archive") for r in roles)
    ):
        raise HTTPException(422, "照片与角色数量必须一致，角色须为 recognize 或 archive")
    return roles


def _check_limits(conn, meal_id, roles):
    rows = (
        conn.execute(
            "SELECT role FROM meal_photos WHERE meal_id=? AND deleted_at IS NULL", (meal_id,)
        ).fetchall()
        if meal_id
        else []
    )
    if len(rows) + len(roles) > 10:
        raise HTTPException(409, "每餐最多 10 张照片")
    if sum(r["role"] == "recognize" for r in rows) + roles.count("recognize") > 5:
        raise HTTPException(409, "每餐最多 5 张识别照片")


async def _save_photos(photos, when):
    saved = []
    for photo in photos:
        try:
            saved.append(storage.save_upload(await photo.read(), when))
        except (storage.StorageError, ValueError) as exc:
            raise HTTPException(422, str(exc)) from exc
    return saved


@router.post("/api/meals/batch", status_code=201)
async def batch_meal(
    background_tasks: BackgroundTasks,
    photos: list[UploadFile] = File(...),
    roles: str | None = Form(None),
    eaten_at: str | None = Form(None),
    slot: str | None = Form(None),
):
    when = _parse_datetime(eaten_at)
    selected = _slot_for(when, slot)
    roles_list = _roles(roles, len(photos))
    _check_limits(None, None, roles_list)
    saved = await _save_photos(photos, when)
    conn = db.connect()
    try:
        with conn:
            conn.execute("BEGIN IMMEDIATE")
            meal_id = conn.execute(
                "INSERT INTO meals (eaten_at,slot,photo_key,thumb_key,status) VALUES (?,?,?,?,?)",
                (
                    when.isoformat(),
                    selected,
                    *saved[0],
                    "pending" if "recognize" in roles_list else "ready",
                ),
            ).lastrowid
            ids = []
            for pos, ((key, thumb), role) in enumerate(zip(saved, roles_list)):
                pid = conn.execute(
                    "INSERT INTO meal_photos (meal_id,photo_key,thumb_key,position,role,status,pending_since) VALUES (?,?,?,?,?,?,CASE WHEN ?='recognize' THEN datetime('now','localtime') ELSE NULL END)",
                    (
                        meal_id,
                        key,
                        thumb,
                        pos,
                        role,
                        "pending" if role == "recognize" else "skipped",
                        role,
                    ),
                ).lastrowid
                if role == "recognize":
                    ids.append(pid)
        result = {
            "id": meal_id,
            "status": "pending" if ids else "ready",
            "photos": _photos(conn, meal_id),
        }
    finally:
        conn.close()
    for (key, _), role in zip(saved, roles_list):
        if role == "archive":
            storage.raw_path(key).unlink(missing_ok=True)
    for pid in ids:
        background_tasks.add_task(_process_photo, pid)
    return result


@router.post("/api/meals/{meal_id}/photos", status_code=201)
async def add_photos(
    meal_id: int,
    background_tasks: BackgroundTasks,
    photos: list[UploadFile] = File(...),
    roles: str | None = Form(None),
):
    roles_list = _roles(roles, len(photos))
    conn = db.connect()
    try:
        row = _get_active_meal(conn, meal_id)
        _check_limits(conn, meal_id, roles_list)
        saved = await _save_photos(photos, datetime.fromisoformat(row["eaten_at"]))
        with conn:
            conn.execute("BEGIN IMMEDIATE")
            _get_active_meal(conn, meal_id)
            _check_limits(conn, meal_id, roles_list)
            pos = conn.execute(
                "SELECT COALESCE(MAX(position),-1)+1 FROM meal_photos WHERE meal_id=?", (meal_id,)
            ).fetchone()[0]
            ids = []
            for offset, ((key, thumb), role) in enumerate(zip(saved, roles_list)):
                pid = conn.execute(
                    "INSERT INTO meal_photos (meal_id,photo_key,thumb_key,position,role,status,pending_since) VALUES (?,?,?,?,?,?,CASE WHEN ?='recognize' THEN datetime('now','localtime') ELSE NULL END)",
                    (
                        meal_id,
                        key,
                        thumb,
                        pos + offset,
                        role,
                        "pending" if role == "recognize" else "skipped",
                        role,
                    ),
                ).lastrowid
                if role == "recognize":
                    ids.append(pid)
            _status(conn, meal_id)
        result = {"meal_id": meal_id, "photos": _photos(conn, meal_id)}
    finally:
        conn.close()
    for (key, _), role in zip(saved, roles_list):
        if role == "archive":
            storage.raw_path(key).unlink(missing_ok=True)
    for pid in ids:
        background_tasks.add_task(_process_photo, pid)
    return result


def _photo(conn, meal_id, photo_id, include_deleted=False):
    _get_active_meal(conn, meal_id)
    row = conn.execute(
        "SELECT * FROM meal_photos WHERE meal_id=? AND id=?"
        + ("" if include_deleted else " AND deleted_at IS NULL"),
        (meal_id, photo_id),
    ).fetchone()
    if row is None:
        raise HTTPException(404, "照片不存在")
    return row


@router.patch("/api/meals/{meal_id}/photos/{photo_id}")
async def change_photo(
    meal_id: int, photo_id: int, payload: PhotoRole, background_tasks: BackgroundTasks
):
    if payload.role not in ("recognize", "archive"):
        raise HTTPException(422, "角色必须是 recognize 或 archive")
    conn = db.connect()
    enqueue = False
    try:
        with conn:
            conn.execute("BEGIN IMMEDIATE")
            row = _photo(conn, meal_id, photo_id)
            if row["role"] != payload.role:
                if payload.role == "recognize":
                    if (
                        conn.execute(
                            "SELECT COUNT(*) FROM meal_photos WHERE meal_id=? AND role='recognize' AND deleted_at IS NULL",
                            (meal_id,),
                        ).fetchone()[0]
                        >= 5
                    ):
                        raise HTTPException(409, "每餐最多 5 张识别照片")
                    enqueue = True
                conn.execute(
                    "UPDATE meal_photos SET role=?, status=?, error=?, attempts=attempts+1,processing_at=NULL, pending_since=CASE WHEN ?='recognize' THEN datetime('now','localtime') ELSE NULL END WHERE id=?",
                    (payload.role, "pending" if enqueue else "skipped", "", payload.role, photo_id),
                )
                _status(conn, meal_id)
        result = next(p for p in _photos(conn, meal_id) if p["id"] == photo_id)
    finally:
        conn.close()
    if enqueue:
        background_tasks.add_task(_process_photo, photo_id)
    return result


@router.delete("/api/meals/{meal_id}/photos/{photo_id}")
async def delete_photo(meal_id: int, photo_id: int):
    conn = db.connect()
    try:
        with conn:
            conn.execute("BEGIN IMMEDIATE")
            row = _photo(conn, meal_id, photo_id)
            keys = [row[k] for k in ("photo_key", "thumb_key", "vlm_key") if k in row.keys()]
            items_removed = conn.execute("DELETE FROM items WHERE meal_id=? AND source_photo_id=?", (meal_id, photo_id)).rowcount
            conn.execute("DELETE FROM meal_photos WHERE id=?", (photo_id,))
            representative = _representative(conn, meal_id)
            conn.execute("UPDATE meals SET photo_key=?,thumb_key=? WHERE id=?", (representative["photo_key"] if representative else None, representative["thumb_key"] if representative else None, meal_id))
            _recalculate(conn, meal_id)
            _status(conn, meal_id)
    finally:
        conn.close()
    removed, _ = storage.remove_photo_files(keys)
    return {"deleted": True, "items_removed": items_removed, "files_removed": removed}


@router.post("/api/meals/{meal_id}/photos/{photo_id}/retry", status_code=202)
async def retry_photo(meal_id: int, photo_id: int, background_tasks: BackgroundTasks):
    conn = db.connect()
    try:
        with conn:
            conn.execute("BEGIN IMMEDIATE")
            row = _photo(conn, meal_id, photo_id)
            if row["role"] == "archive":
                raise HTTPException(409, "仅存档的照片不参与识别")
            if row["status"] == "ready":
                raise HTTPException(409, "这张照片已经识别完成")
            if row["status"] == "pending" and (not row["processing_at"] or _pending_seconds(row, "processing_at") < 180):
                raise HTTPException(409, "照片正在识别中")
            if row["status"] not in ("pending", "failed"):
                raise HTTPException(409, "照片无法重试")
            conn.execute("UPDATE meal_photos SET status='pending',error='',processing_at=NULL,winning_variant=NULL,attempts=attempts+1,pending_since=datetime('now','localtime') WHERE id=?", (photo_id,))
            _status(conn, meal_id)
    finally:
        conn.close()
    background_tasks.add_task(_process_photo, photo_id)
    return {"photo_id": photo_id, "status": "pending"}


@router.post("/api/meals/{meal_id}/photo", dependencies=[Depends(require_user)])
async def meal_photo(meal_id: int, photo: UploadFile = File(...)) -> MealResponse:
    conn = db.connect()
    try:
        row = _get_active_meal(conn, meal_id)
        try:
            photo_key, thumb_key = storage.save_upload(
                await photo.read(), datetime.fromisoformat(row["eaten_at"])
            )
        except storage.StorageError as exc:
            raise HTTPException(422, str(exc)) from exc
        with conn:
            old = _representative(conn, meal_id)
            if old:
                old_keys = [old[k] for k in ("photo_key", "thumb_key", "vlm_key") if k in old.keys()]
                conn.execute("DELETE FROM items WHERE meal_id=? AND source_photo_id=?", (meal_id, old["id"]))
                conn.execute("DELETE FROM meal_photos WHERE id=?", (old["id"],))
                _recalculate(conn, meal_id)
            pos = conn.execute(
                "SELECT COALESCE(MAX(position),-1)+1 FROM meal_photos WHERE meal_id=?", (meal_id,)
            ).fetchone()[0]
            conn.execute(
                "INSERT INTO meal_photos (meal_id,photo_key,thumb_key,position,role,status) VALUES (?,?,?,?,'archive','skipped')",
                (meal_id, photo_key, thumb_key, pos),
            )
            conn.execute(
                "UPDATE meals SET photo_key=?, thumb_key=? WHERE id=?",
                (photo_key, thumb_key, meal_id),
            )
            if row["status"] != "confirmed":
                _status(conn, meal_id)
        if old:
            storage.remove_photo_files(old_keys)
        row = _get_active_meal(conn, meal_id)
        items = _meal_items(conn, meal_id)
        storage.raw_path(photo_key).unlink(missing_ok=True)
        return _meal_dict(conn, row, items)
    finally:
        conn.close()


@router.get("/api/meals/{meal_id}")
async def get_meal(meal_id: int) -> MealResponse:
    conn = db.connect()
    try:
        row = _get_active_meal(conn, meal_id)
        item_rows = _meal_items(conn, meal_id)
        return _meal_dict(conn, row, item_rows)
    finally:
        conn.close()


@router.post("/api/meals/{meal_id}/retry", status_code=202, dependencies=[Depends(require_user)])
async def retry_meal(meal_id: int, background_tasks: BackgroundTasks) -> dict[str, Any]:
    conn = db.connect()
    try:
        with conn:
            row = _get_active_meal(conn, meal_id)
            photo_key = row["photo_key"]
            if not photo_key:
                raise HTTPException(status_code=409, detail="没有原图，无法重试")
            if row["status"] == "pending":
                raise HTTPException(409, "正在识别中")
            photo = _representative(conn, meal_id)
            if not photo or photo["role"] != "recognize" or photo["status"] != "failed":
                raise HTTPException(409, "没有可重试的识别图片")
            conn.execute(
                "UPDATE meal_photos SET status='pending',error='',processing_at=NULL,winning_variant=NULL,attempts=attempts+1,pending_since=datetime('now','localtime') WHERE id=?", (photo["id"],)
            )
            updated = conn.execute(
                "UPDATE meals SET status='pending', vlm_raw=NULL "
                "WHERE id=? AND deleted_at IS NULL AND status != 'pending'",
                (meal_id,),
            )
            if updated.rowcount == 0:
                raise HTTPException(status_code=409, detail="正在识别中")
    finally:
        conn.close()
    background_tasks.add_task(_process_meal, meal_id, photo_key)
    return {"id": meal_id, "status": "pending"}


@router.patch("/api/meals/{meal_id}/items/{item_id}")
async def replace_meal_item(meal_id: int, item_id: int, payload: ItemIn) -> MealResponse:
    if (payload.food_id is None) == (payload.pantry_id is None):
        raise HTTPException(422, "请选择一个食物来源")
    conn = db.connect()
    try:
        _get_active_meal(conn, meal_id)
        item = conn.execute("SELECT * FROM items WHERE id=? AND meal_id=?", (item_id, meal_id)).fetchone()
        if item is None:
            raise HTTPException(404, "食物条目不存在")
        if item["is_oil"]:
            raise HTTPException(422, "不能替换烹调油")
        table, source_id = ("foods", payload.food_id) if payload.food_id is not None else ("pantry", payload.pantry_id)
        basis = conn.execute(f"SELECT * FROM {table} WHERE id=?", (source_id,)).fetchone()
        if basis is None:
            raise HTTPException(404, "食物来源不存在")
        grams = item["grams"]
        raw_name = f"__pantry__:{source_id}:{basis['name']}" if table == "pantry" else basis["name"]
        with conn:
            conn.execute("""UPDATE items SET food_id=?, name_raw=?, name_norm=?, kcal=?, protein=?,
                         fat=?, carb=?, manual=?, rough=0, rough_category=NULL, rough_match_food_id=NULL, rough_match_name=NULL, rough_per100_kcal=NULL, rough_per100_protein=NULL,
                         rough_per100_fat=NULL, rough_per100_carb=NULL, override_per100_kcal=NULL, override_per100_protein=NULL, override_per100_fat=NULL, override_per100_carb=NULL, confidence=1, user_edited=1
                         WHERE id=? AND meal_id=?""",
                         (payload.food_id, raw_name, basis["name"],
                          *(grams * _number(basis[k + "100"]) / 100 for k in ("kcal", "protein", "fat", "carb")),
                          0, item_id, meal_id))
            _recalculate(conn, meal_id)
        return _meal_dict(conn, _get_active_meal(conn, meal_id), _meal_items(conn, meal_id))
    finally:
        conn.close()


@router.patch("/api/meals/{meal_id}")
async def patch_meal(meal_id: int, payload: MealPatch) -> MealResponse:
    conn = db.connect()
    try:
        row = _get_active_meal(conn, meal_id)
        values = payload.model_dump(exclude_unset=True)
        when = payload.eaten_at or datetime.fromisoformat(row["eaten_at"])
        selected_slot = (
            _slot_for(when, payload.slot)
            if payload.slot is not None or payload.eaten_at is not None
            else row["slot"]
        )
        note = (
            payload.note
            if "note" in values and payload.note is not None
            else ("" if "note" in values else row["note"])
        )
        oil_mode = payload.oil_mode if payload.oil_mode is not None else row["oil_mode"]
        if "oil_mode" in values and payload.oil_mode is None:
            raise HTTPException(422, "油模式不能为空")
        oil_row = conn.execute("SELECT id FROM foods WHERE name=?", ("花生油",)).fetchone()
        oil_id = oil_row["id"] if oil_row else None

        def is_oil(raw):
            return bool(raw.get("is_oil") or (oil_id is not None and raw.get("food_id") == oil_id))

        if payload.items is not None and any(is_oil(item.model_dump()) for item in payload.items):
            oil_mode = "manual"
        if payload.oil_mode == "manual" and (
            payload.items is None or sum(is_oil(item.model_dump()) for item in payload.items) != 1
        ):
            raise HTTPException(422, "manual 模式必须包含一条油条目")
        replacement = []
        if payload.items is not None or row["status"] in ("ready", "confirmed"):
            sources = (
                payload.items
                if payload.items is not None
                else [
                    dict(item)
                    for item in conn.execute(
                        "SELECT * FROM items WHERE meal_id=? ORDER BY id", (meal_id,)
                    )
                ]
            )
            _write_items(conn, meal_id, sources, oil_mode, preserve_existing=payload.items is None)
        item_rows = _meal_items(conn, meal_id)
        total_kcal = sum(_number(item["kcal"]) for item in item_rows)
        total_protein = sum(_number(item["protein"]) for item in item_rows)
        low, high = nutrition.kcal_bounds(total_kcal, item_rows)
        with conn:
            conn.execute(
                """UPDATE meals SET eaten_at=?, slot=?, note=?, est_kcal=?, est_kcal_low=?,
                   est_kcal_high=?, est_protein=?, oil_mode=?, status='confirmed' WHERE id=?""",
                (
                    when.isoformat(),
                    selected_slot,
                    note,
                    total_kcal,
                    low,
                    high,
                    total_protein,
                    oil_mode,
                    meal_id,
                ),
            )
        row = conn.execute("SELECT * FROM meals WHERE id=?", (meal_id,)).fetchone()
        item_rows = _meal_items(conn, meal_id)
        return _meal_dict(conn, row, item_rows)
    finally:
        conn.close()


@router.delete("/api/meals/{meal_id}")
async def delete_meal(meal_id: int) -> dict[str, Any]:
    conn = db.connect()
    try:
        with conn:
            conn.execute("BEGIN IMMEDIATE")
            meal = _get_active_meal(conn, meal_id)
            keys = [meal["photo_key"], meal["thumb_key"]]
            for photo in conn.execute("SELECT * FROM meal_photos WHERE meal_id=?", (meal_id,)):
                keys.extend(photo[k] for k in ("photo_key", "thumb_key", "vlm_key") if k in photo.keys())
            conn.execute("DELETE FROM meals WHERE id=?", (meal_id,))
            conn.execute("DELETE FROM items WHERE meal_id=?", (meal_id,))
            conn.execute("DELETE FROM meal_photos WHERE meal_id=?", (meal_id,))
    finally:
        conn.close()
    removed, failed = storage.remove_photo_files(keys)
    return {"deleted": True, "files_removed": removed, "files_failed": failed}


@router.get("/api/media/{path:path}")
async def get_media(path: str) -> FileResponse:
    """安全返回照片文件，并限制为登录用户可访问。"""
    relative = Path(path)
    if relative.is_absolute() or relative.suffix.lower() not in MEDIA_EXTENSIONS:
        raise HTTPException(status_code=404, detail="媒体不存在")
    root = (storage.DATA_DIR / "photos").resolve()
    candidate = (root / relative).resolve()
    root_text = str(root)
    candidate_text = str(candidate)
    if not (candidate_text == root_text or candidate_text.startswith(root_text + os.sep)):
        raise HTTPException(status_code=404, detail="媒体不存在")
    if not candidate.is_file():
        raise HTTPException(status_code=404, detail="媒体不存在")
    media_types = {
        ".jpg": "image/jpeg",
        ".jpeg": "image/jpeg",
        ".png": "image/png",
        ".webp": "image/webp",
        ".heic": "image/heic",
    }
    return FileResponse(
        candidate,
        media_type=media_types[candidate.suffix.lower()],
        headers={"Cache-Control": "private, max-age=86400"},
    )
