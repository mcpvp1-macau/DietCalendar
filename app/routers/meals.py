"""餐食上传、识别、编辑、软删与媒体路由。"""

import json
import os
import re
from datetime import datetime
from pathlib import Path
from typing import Any

from fastapi import APIRouter, BackgroundTasks, Depends, File, Form, HTTPException, UploadFile
from fastapi.responses import FileResponse

from app import db
from app.auth import require_user
from app.schemas import ItemOut, MealOut, MealPatch, QuickMeal
from app.services import nutrition, storage, vision


router = APIRouter(tags=["餐食"])
SLOTS = {"breakfast", "lunch", "dinner", "snack"}
MEDIA_EXTENSIONS = {".jpg", ".jpeg", ".png", ".webp", ".heic"}


class MealItemResponse(ItemOut):
    matched: bool


class MealResponse(MealOut):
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
    if current >= datetime.strptime("05:00", "%H:%M").time() and current < datetime.strptime("10:30", "%H:%M").time():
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
    return conn.execute(
        """SELECT items.*, COALESCE(foods.category, pantry.category, '') AS category,
                  pantry.photo_key AS pantry_photo_key, pantry.id AS pantry_id
           FROM items LEFT JOIN foods ON foods.id=items.food_id
           LEFT JOIN pantry ON substr(items.name_raw, 1, length('__pantry__:' || pantry.id || ':')) = '__pantry__:' || pantry.id || ':'
           WHERE items.meal_id=? ORDER BY items.id""", (meal_id,),
    ).fetchall()


def _meal_dict(row: Any, item_rows: list[Any]) -> dict[str, Any]:
    items = [dict(item) for item in item_rows]
    for item in items:
        photo_key = item.pop("pantry_photo_key", None)
        item["thumb_url"] = "/api/media/" + str(photo_key).lstrip("/") if photo_key else None
        if re.match(r"^__pantry__:\d+:" , item["name_raw"]):
            item["name_raw"] = item["name_raw"].split(":", 2)[2]
        item["manual"] = int(item["manual"] or 0)
        item["matched"] = item["food_id"] is not None or bool(item["manual"]) or bool(item["is_oil"])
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
        "photo_key": row["photo_key"],
        "thumb_key": row["thumb_key"],
        "photo_url": "/api/media/" + str(row["photo_key"]).lstrip("/") if row["photo_key"] else None,
        "thumb_url": "/api/media/" + str(row["thumb_key"]).lstrip("/") if row["thumb_key"] else None,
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
    row = conn.execute("SELECT * FROM meals WHERE id=? AND deleted_at IS NULL", (meal_id,)).fetchone()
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


def _process_meal(meal_id: int, photo_key: str) -> None:
    """后台执行视觉估计、营养换算并持久化结果。"""
    conn = db.connect()
    try:
        try:
            raw = vision.estimate(storage.photo_path(photo_key))
            if isinstance(raw, str):
                raw = json.loads(raw)
            raw = raw if isinstance(raw, dict) else {"items": raw}
            estimated_items = raw.get("items", [])
            computed = nutrition.compute_items(conn, estimated_items)
            if isinstance(computed, dict):
                computed_items = computed.get("items", [])
            else:
                computed_items = computed if isinstance(computed, list) else []
            total_kcal = _number(
                computed.get("kcal_total") if isinstance(computed, dict) else None,
                sum(_number(item.get("kcal")) for item in computed_items),
            )
            total_protein = _number(
                computed.get("protein") if isinstance(computed, dict) else None,
                sum(_number(item.get("protein")) for item in computed_items),
            )
            low = _number(
                computed.get("kcal_low") if isinstance(computed, dict) else raw.get("kcal_low"),
                total_kcal * 0.85,
            )
            high = _number(
                computed.get("kcal_high") if isinstance(computed, dict) else raw.get("kcal_high"),
                total_kcal * 1.15,
            )
            with conn:
                conn.execute("DELETE FROM items WHERE meal_id=?", (meal_id,))
                for item in computed_items:
                    name_raw = str(item.get("name_raw") or item.get("name") or "未命名")
                    name_norm = str(item.get("name_norm") or item.get("name") or name_raw)
                    conn.execute(
                        """INSERT INTO items
                        (meal_id, food_id, name_raw, name_norm, grams, method, kcal,
                         protein, fat, carb, is_oil, confidence, rough, user_edited)
                        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 0)""",
                        (
                            meal_id,
                            item.get("food_id"),
                            name_raw,
                            name_norm,
                            _number(item.get("grams")),
                            str(item.get("method") or ""),
                            _number(item.get("kcal")),
                            _number(item.get("protein")),
                            _number(item.get("fat")),
                            _number(item.get("carb")),
                            int(bool(item.get("is_oil", False))),
                            _number(item.get("confidence")),
                            int(bool(item.get("rough", False))),
                        ),
                    )
                conn.execute(
                    """UPDATE meals SET est_kcal=?, est_kcal_low=?, est_kcal_high=?,
                       est_protein=?, vlm_raw=?, status='ready' WHERE id=?""",
                    (total_kcal, low, high, total_protein, json.dumps(raw, ensure_ascii=False), meal_id),
                )
        except Exception as exc:
            with conn:
                conn.execute(
                    "UPDATE meals SET status='failed', vlm_raw=? WHERE id=?",
                    (json.dumps({"error": str(exc)}, ensure_ascii=False), meal_id),
                )
    finally:
        conn.close()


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
    photo_key, thumb_key = storage.save_upload(data, when)
    conn = db.connect()
    try:
        with conn:
            cursor = conn.execute(
                """INSERT INTO meals (eaten_at, slot, photo_key, thumb_key, status)
                   VALUES (?, ?, ?, ?, 'pending')""",
                (when.isoformat(), selected_slot, photo_key, thumb_key),
            )
            meal_id = cursor.lastrowid
    finally:
        conn.close()
    background_tasks.add_task(_process_meal, meal_id, photo_key)
    return {"id": meal_id, "status": "pending"}


@router.get("/api/meals")
async def list_meals() -> list[MealResponse]:
    conn = db.connect()
    try:
        rows = conn.execute("SELECT * FROM meals WHERE deleted_at IS NULL ORDER BY eaten_at DESC").fetchall()
        return [
            _meal_dict(row, _meal_items(conn, row["id"]))
            for row in rows
        ]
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
                    record = conn.execute("SELECT * FROM pantry WHERE id=?", (item.pantry_id,)).fetchone()
                    if record is None:
                        raise HTTPException(404, "储藏库条目不存在")
                elif item.food_id is not None:
                    record = conn.execute("SELECT * FROM foods WHERE id=?", (item.food_id,)).fetchone()
                    if record is None:
                        raise HTTPException(404, "食物不存在")
                    food_id = item.food_id
                if record is not None:
                    name = record["name"]
                    nutrients = [item.grams * (record[key] or 0) / 100 for key in
                                 ("kcal100", "protein100", "fat100", "carb100")]
                else:
                    nutrients = [item.kcal, item.protein, item.fat, item.carb]
                    if any(value is None for value in nutrients):
                        raise HTTPException(422, "手动条目需要全部营养数值")
                    name = item.name or "未命名"
                conn.execute(
                    """INSERT INTO items (meal_id, food_id, name_raw, name_norm, grams,
                       kcal, protein, fat, carb, method, is_oil, confidence, user_edited, manual)
                       VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 1, 1, ?)""",
                    (meal_id, food_id, f"__pantry__:{item.pantry_id}:{name}" if item.pantry_id is not None else name, name, item.grams, *nutrients, item.method, int(item.is_oil), int(record is None or item.pantry_id is not None)),
                )
            rows = _meal_items(conn, meal_id)
            total = sum(row["kcal"] for row in rows)
            protein = sum(row["protein"] for row in rows)
            conn.execute("UPDATE meals SET est_kcal=?, est_kcal_low=?, est_kcal_high=?, est_protein=? WHERE id=?",
                         (total, total * 0.85, total * 1.15, protein, meal_id))
        return _meal_dict(_get_active_meal(conn, meal_id), rows)
    finally:
        conn.close()


@router.post("/api/meals/{meal_id}/photo", dependencies=[Depends(require_user)])
async def meal_photo(meal_id: int, photo: UploadFile = File(...)) -> MealResponse:
    conn = db.connect()
    try:
        row = _get_active_meal(conn, meal_id)
        try:
            photo_key, thumb_key = storage.save_upload(await photo.read(), datetime.fromisoformat(row["eaten_at"]))
        except storage.StorageError as exc:
            raise HTTPException(422, str(exc)) from exc
        with conn:
            conn.execute("UPDATE meals SET photo_key=?, thumb_key=? WHERE id=?", (photo_key, thumb_key, meal_id))
        row = _get_active_meal(conn, meal_id)
        items = _meal_items(conn, meal_id)
        return _meal_dict(row, items)
    finally:
        conn.close()


@router.get("/api/meals/{meal_id}")
async def get_meal(meal_id: int) -> MealResponse:
    conn = db.connect()
    try:
        row = _get_active_meal(conn, meal_id)
        item_rows = _meal_items(conn, meal_id)
        return _meal_dict(row, item_rows)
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


@router.patch("/api/meals/{meal_id}")
async def patch_meal(meal_id: int, payload: MealPatch) -> MealResponse:
    conn = db.connect()
    try:
        row = _get_active_meal(conn, meal_id)
        values = payload.model_dump(exclude_unset=True)
        when = payload.eaten_at or datetime.fromisoformat(row["eaten_at"])
        selected_slot = _slot_for(when, payload.slot) if payload.slot is not None else row["slot"]
        note = payload.note if "note" in values and payload.note is not None else ("" if "note" in values else row["note"])
        oil_mode = payload.oil_mode if payload.oil_mode is not None else row["oil_mode"]
        if "oil_mode" in values and payload.oil_mode is None:
            raise HTTPException(422, "油模式不能为空")
        oil_row = conn.execute("SELECT id FROM foods WHERE name=?", ("花生油",)).fetchone()
        oil_id = oil_row["id"] if oil_row else None
        def is_oil(raw):
            return bool(raw.get("is_oil") or (oil_id is not None and raw.get("food_id") == oil_id))

        if payload.oil_mode == "manual" and (payload.items is None or sum(is_oil(item.model_dump()) for item in payload.items) != 1):
            raise HTTPException(422, "manual 模式必须包含一条油条目")
        replacement = []
        if payload.items is not None or row["status"] in ("ready", "confirmed"):
            sources = (payload.items if payload.items is not None else
                       [dict(item) for item in conn.execute("SELECT * FROM items WHERE meal_id=? ORDER BY id", (meal_id,))])
            for item in sources:
                raw = item if isinstance(item, dict) else item.model_dump()
                if is_oil(raw):
                    if oil_mode == "manual":
                        replacement.append({**raw, "is_oil": True, "name_raw": raw.get("name_raw") or raw.get("name") or "烹调油",
                                            "name_norm": raw.get("name_norm") or raw.get("name_raw") or raw.get("name") or "烹调油",
                                            "method": raw.get("method") or "",
                                            **{key: _number(raw.get(key)) for key in ("grams", "kcal", "protein", "fat", "carb", "confidence")},
                                            "manual": bool(raw.get("manual")), "rough": bool(raw.get("rough"))})
                    continue
                if payload.items is None:
                    replacement.append(raw)
                    continue
                food_id = raw.get("food_id")
                food = conn.execute("SELECT * FROM foods WHERE id=?", (food_id,)).fetchone() if food_id else None
                grams = _number(raw.get("grams"))
                if raw.get("manual"):
                    name_raw = str(raw.get("name_raw") or raw.get("name") or "未命名")
                    name_norm = str(raw.get("name_norm") or name_raw)
                    kcal = _number(raw.get("kcal"))
                    protein = _number(raw.get("protein"))
                    fat = _number(raw.get("fat"))
                    carb = _number(raw.get("carb"))
                elif food is not None:
                    name_raw = str(raw.get("name_raw") or raw.get("name") or food["name"])
                    name_norm = food["name"]
                    kcal = grams * _number(food["kcal100"]) / 100
                    protein = grams * _number(food["protein100"]) / 100
                    fat = grams * _number(food["fat100"]) / 100
                    carb = grams * _number(food["carb100"]) / 100
                else:
                    food_id = None
                    name_raw = str(raw.get("name_raw") or raw.get("name") or "未命名")
                    name_norm = str(raw.get("name_norm") or name_raw)
                    kcal = _number(raw.get("kcal"))
                    protein = _number(raw.get("protein"))
                    fat = _number(raw.get("fat"))
                    carb = _number(raw.get("carb"))
                replacement.append({"food_id": food_id, "name_raw": f"__pantry__:{raw['pantry_id']}:{name_norm}" if raw.get("pantry_id") and raw.get("manual") else name_raw, "name_norm": name_norm,
                                    "grams": grams, "method": str(raw.get("method") or ""),
                                    "kcal": kcal, "protein": protein, "fat": fat, "carb": carb,
                                    "confidence": _number(raw.get("confidence")), "is_oil": False,
                                    "manual": bool(raw.get("manual")),
                                    "rough": bool(raw.get("rough") and not raw.get("manual") and food is None)})
            replacement = nutrition.derive_oil(conn, replacement, oil_mode)
            with conn:
                conn.execute("DELETE FROM items WHERE meal_id=?", (meal_id,))
                conn.executemany(
                    """INSERT INTO items
                    (meal_id, food_id, name_raw, name_norm, grams, method, kcal, protein,
                     fat, carb, confidence, is_oil, manual, rough, user_edited)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 1)""",
                    [(meal_id, *(item.get(key) for key in ("food_id", "name_raw", "name_norm", "grams", "method", "kcal", "protein", "fat", "carb", "confidence", "is_oil", "manual", "rough"))) for item in replacement],
                )
        item_rows = _meal_items(conn, meal_id)
        total_kcal = sum(_number(item["kcal"]) for item in item_rows)
        total_protein = sum(_number(item["protein"]) for item in item_rows)
        has_rough = any(item["rough"] for item in item_rows)
        with conn:
            conn.execute(
                """UPDATE meals SET eaten_at=?, slot=?, note=?, est_kcal=?, est_kcal_low=?,
                   est_kcal_high=?, est_protein=?, oil_mode=?, status='confirmed' WHERE id=?""",
                (when.isoformat(), selected_slot, note, total_kcal, total_kcal * (0.7 if has_rough else 0.85),
                 total_kcal * (1.35 if has_rough else 1.15), total_protein, oil_mode, meal_id),
            )
        row = conn.execute("SELECT * FROM meals WHERE id=?", (meal_id,)).fetchone()
        item_rows = _meal_items(conn, meal_id)
        return _meal_dict(row, item_rows)
    finally:
        conn.close()


@router.delete("/api/meals/{meal_id}")
async def delete_meal(meal_id: int) -> dict[str, bool]:
    conn = db.connect()
    try:
        _get_active_meal(conn, meal_id)
        with conn:
            conn.execute("UPDATE meals SET deleted_at=datetime('now','localtime') WHERE id=?", (meal_id,))
        return {"deleted": True}
    finally:
        conn.close()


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
