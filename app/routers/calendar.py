"""日历与每日目标路由。"""

from contextlib import closing
from datetime import date, datetime
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from fastapi import APIRouter, Depends, HTTPException

from app import db
from app.auth import require_user
from app.config import settings
from app.schemas import TargetIn, TargetOut

router = APIRouter(tags=["日历"], dependencies=[Depends(require_user)])


def _local_today() -> date:
    try:
        return datetime.now(ZoneInfo(settings.tz)).date()
    except ZoneInfoNotFoundError:
        return date.today()


def _number(value: object) -> float:
    return float(value or 0)


def _target_payload(conn, effective_date: date) -> dict[str, object]:
    row = conn.execute(
        """SELECT kcal, protein_g, carb_g, fat_g, effective_from
           FROM targets WHERE effective_from <= ?
           ORDER BY effective_from DESC, id DESC LIMIT 1""",
        (effective_date.isoformat(),),
    ).fetchone()
    if row is not None:
        return {
            "kcal": _number(row["kcal"]),
            "protein_g": _number(row["protein_g"]),
            "carb_g": _number(row["carb_g"]),
            "fat_g": _number(row["fat_g"]),
            "effective_from": row["effective_from"],
        }

    def setting_number(key: str, default: float) -> float:
        setting = conn.execute("SELECT value FROM settings WHERE key=?", (key,)).fetchone()
        if setting is None:
            return default
        try:
            return float(setting["value"])
        except (TypeError, ValueError):
            return default

    kcal = setting_number("daily_kcal", float(settings.daily_kcal))
    protein = setting_number("protein_g", float(settings.protein_g))
    # When only kcal/protein settings exist, use a conventional 50/30 kcal
    # split for carbohydrate/fat; the protein calories are retained separately.
    carb = kcal * 0.5 / 4
    fat = kcal * 0.3 / 9
    return {
        "kcal": kcal,
        "protein_g": protein,
        "carb_g": carb,
        "fat_g": fat,
        "effective_from": effective_date.isoformat(),
    }


@router.get("/api/targets", response_model=TargetOut)
async def get_targets() -> dict[str, object]:
    today = _local_today()
    with closing(db.connect()) as conn:
        return _target_payload(conn, today)


@router.put("/api/targets", response_model=TargetOut)
async def put_targets(payload: TargetIn) -> dict[str, object]:
    today = _local_today()
    with closing(db.connect()) as conn:
        with conn:
            conn.execute(
                """INSERT INTO targets (effective_from, kcal, protein_g, carb_g, fat_g)
                   VALUES (?, ?, ?, ?, ?)
                   ON CONFLICT(effective_from) DO UPDATE SET
                     kcal=excluded.kcal, protein_g=excluded.protein_g,
                     carb_g=excluded.carb_g, fat_g=excluded.fat_g""",
                (today.isoformat(), payload.kcal, payload.protein_g, payload.carb_g, payload.fat_g),
            )
        return _target_payload(conn, today)


def _month_bounds(month: str | None) -> tuple[str, str, str]:
    selected = month or _local_today().strftime("%Y-%m")
    try:
        first = datetime.strptime(selected, "%Y-%m").date().replace(day=1)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail="month 必须是 YYYY-MM") from exc
    if first.month == 12:
        next_month = first.replace(year=first.year + 1, month=1)
    else:
        next_month = first.replace(month=first.month + 1)
    return selected, first.isoformat(), next_month.isoformat()


@router.get("/api/calendar")
async def get_calendar(month: str | None = None) -> dict[str, object]:
    """返回当月有餐食记录的日期汇总。"""
    month_text, first_day, next_month = _month_bounds(month)
    grouped: dict[str, dict[str, object]] = {}
    with closing(db.connect()) as conn:
        rows = conn.execute(
            """SELECT id, eaten_at, thumb_key, est_kcal, est_protein
               FROM meals
               WHERE deleted_at IS NULL
                 AND substr(eaten_at, 1, 10) >= ?
                 AND substr(eaten_at, 1, 10) < ?
               ORDER BY eaten_at ASC, id ASC""",
            (first_day, next_month),
        ).fetchall()
        for row in rows:
            day = str(row["eaten_at"])[:10]
            summary = grouped.setdefault(
                day,
                {"date": day, "kcal": 0.0, "protein": 0.0, "count": 0, "thumb_url": None, "meal_ids": []},
            )
            summary["kcal"] = float(summary["kcal"]) + _number(row["est_kcal"])
            summary["protein"] = float(summary["protein"]) + _number(row["est_protein"])
            summary["count"] = int(summary["count"]) + 1
            meal_ids = summary["meal_ids"]
            assert isinstance(meal_ids, list)
            meal_ids.append(row["id"])
            if row["thumb_key"]:
                summary["thumb_url"] = "/api/media/" + str(row["thumb_key"]).lstrip("/")

        days = list(grouped.values())
        logged_days = len(days)
        month_kcal_avg = (
            sum(float(day["kcal"]) for day in days) / logged_days if logged_days else 0
        )
        return {
            "month": month_text,
            "targets": {
                key: value for key, value in _target_payload(conn, _local_today()).items()
                if key in {"kcal", "protein_g"}
            },
            "days": days,
            "month_kcal_avg": round(month_kcal_avg, 2),
            "logged_days": logged_days,
        }
