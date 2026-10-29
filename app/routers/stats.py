"""区间统计路由。"""

from contextlib import closing
from datetime import date, datetime, timedelta

from fastapi import APIRouter, Depends, HTTPException, Query

from app import db
from app.auth import require_user
from app.config import settings

router = APIRouter(tags=["统计"], dependencies=[Depends(require_user)])


def _local_today() -> date:
    try:
        from zoneinfo import ZoneInfo

        return datetime.now(ZoneInfo(settings.tz)).date()
    except Exception:
        return date.today()


def _target(conn, today: date) -> tuple[float, float]:
    row = conn.execute(
        """SELECT kcal, protein_g FROM targets
           WHERE effective_from <= ?
           ORDER BY effective_from DESC, id DESC LIMIT 1""",
        (today.isoformat(),),
    ).fetchone()
    if row is not None:
        return float(row["kcal"]), float(row["protein_g"])

    def setting_number(key: str, default: float) -> float:
        value = conn.execute("SELECT value FROM settings WHERE key=?", (key,)).fetchone()
        try:
            return float(value["value"]) if value is not None else default
        except (TypeError, ValueError):
            return default

    return setting_number("daily_kcal", float(settings.daily_kcal)), setting_number(
        "protein_g", float(settings.protein_g)
    )


def _parse_date(value: str | None, name: str, default: date) -> date:
    if value is None:
        return default
    try:
        return date.fromisoformat(value)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=f"{name} 必须是 YYYY-MM-DD") from exc


def _date_range(start: date, end: date):
    current = start
    while current <= end:
        yield current
        current += timedelta(days=1)


@router.get("/api/stats")
async def get_stats(
    from_date: str | None = Query(default=None, alias="from"),
    to_date: str | None = Query(default=None, alias="to"),
) -> dict[str, object]:
    today = _local_today()
    start = _parse_date(from_date, "from", today - timedelta(days=29))
    end = _parse_date(to_date, "to", today)
    if start > end:
        raise HTTPException(status_code=422, detail="from 不能晚于 to")
    start_text, end_text = start.isoformat(), end.isoformat()

    with closing(db.connect()) as conn:
        target_kcal, target_protein = _target(conn, today)
        meal_rows = conn.execute(
            """SELECT id, substr(eaten_at, 1, 10) AS day, slot,
                      COALESCE(est_kcal, 0) AS kcal,
                      COALESCE(est_protein, 0) AS protein
               FROM meals
               WHERE deleted_at IS NULL
                 AND substr(eaten_at, 1, 10) BETWEEN ? AND ?
               ORDER BY eaten_at ASC, id ASC""",
            (start_text, end_text),
        ).fetchall()

        meal_days = {str(row["day"]) for row in meal_rows if float(row["kcal"] or 0) > 0}
        by_day: dict[str, dict[str, float]] = {}
        by_slot: dict[str, dict[str, float]] = {
            slot: {"kcal": 0.0, "count": 0} for slot in ("breakfast", "lunch", "dinner", "snack")
        }
        for row in meal_rows:
            day = by_day.setdefault(str(row["day"]), {"kcal": 0.0, "protein": 0.0})
            day["kcal"] += float(row["kcal"] or 0)
            day["protein"] += float(row["protein"] or 0)
            if str(row["day"]) in meal_days:
                slot = row["slot"] if row["slot"] in by_slot else "snack"
                by_slot[slot]["kcal"] += float(row["kcal"] or 0)
                by_slot[slot]["count"] += 1

        logged_days = len(meal_days)
        effective_data = [by_day[day] for day in meal_days]
        total_kcal = sum(day["kcal"] for day in effective_data)
        total_protein = sum(day["protein"] for day in effective_data)
        on_target_days = sum(
            0.9 * target_kcal <= day["kcal"] <= 1.1 * target_kcal for day in effective_data
        )
        protein_hit_days = sum(day["protein"] >= target_protein for day in effective_data)

        for values in by_slot.values():
            if values["count"]:
                values["kcal"] /= values["count"]

        macro = conn.execute(
            """SELECT COALESCE(SUM(i.protein), 0) AS protein,
                      COALESCE(SUM(i.fat), 0) AS fat,
                      COALESCE(SUM(i.carb), 0) AS carb
               FROM items i JOIN meals m ON m.id=i.meal_id
               WHERE m.deleted_at IS NULL
                 AND substr(m.eaten_at, 1, 10) BETWEEN ? AND ?
                 AND EXISTS (SELECT 1 FROM meals valid
                             WHERE valid.deleted_at IS NULL AND valid.est_kcal > 0
                               AND substr(valid.eaten_at, 1, 10) = substr(m.eaten_at, 1, 10))""",
            (start_text, end_text),
        ).fetchone()
        protein_cal = float(macro["protein"] or 0) * 4
        fat_cal = float(macro["fat"] or 0) * 9
        carb_cal = float(macro["carb"] or 0) * 4
        macro_total = protein_cal + fat_cal + carb_cal
        macro_ratio = (
            {
                "protein": round(protein_cal / macro_total, 4),
                "fat": round(fat_cal / macro_total, 4),
                "carb": round(carb_cal / macro_total, 4),
            }
            if macro_total
            else {"protein": 0, "fat": 0, "carb": 0}
        )
        series = [
            {
                "date": current.isoformat(),
                "kcal": round(by_day[current.isoformat()]["kcal"], 2)
                if current.isoformat() in by_day
                else None,
                "protein": round(by_day[current.isoformat()]["protein"], 2)
                if current.isoformat() in by_day
                else None,
            }
            for current in _date_range(start, end)
        ]
        expenditure = {row["date"]: float(row["total_kcal"]) for row in conn.execute(
            "SELECT date,total_kcal FROM daily_expenditure WHERE date BETWEEN ? AND ?", (start_text, end_text))}
        matched_expenditure = {day: expenditure[day] for day in meal_days if day in expenditure}
        paired = [by_day[day]["kcal"] - value for day, value in matched_expenditure.items()]
        weights = [dict(row) for row in conn.execute(
            "SELECT date,kg FROM body_weight WHERE date BETWEEN ? AND ? ORDER BY date", (start_text, end_text))]
        from app.routers.calendar import _target_payload
        deficit = _target_payload(conn, today)["deficit_kcal"]
        return {
            "avg_expenditure": round(sum(matched_expenditure.values()) / len(matched_expenditure), 2) if matched_expenditure else 0,
            "effective_days": logged_days,
            "days_with_expenditure": len(matched_expenditure),
            "comparison_series": [{"date": day, "intake": round(by_day[day]["kcal"], 2),
                                   "expenditure": expenditure.get(day)} for day in sorted(meal_days)],
            "avg_delta": round(sum(paired) / len(paired), 2) if paired else 0,
            "cumulative_deficit": round(-sum(paired), 2),
            "deficit_target": deficit,
            "expenditure_series": [{"date": d.isoformat(), "kcal": expenditure.get(d.isoformat())} for d in _date_range(start, end)],
            "weight_series": weights,
            "weight_change": round(weights[-1]["kg"] - weights[0]["kg"], 1) if len(weights) >= 2 else None,
            "from": start_text,
            "to": end_text,
            "days": (end - start).days + 1,
            "logged_days": logged_days,
            "avg_kcal": round(total_kcal / logged_days, 2) if logged_days else 0,
            "avg_protein": round(total_protein / logged_days, 2) if logged_days else 0,
            "target_kcal": target_kcal,
            "target_protein": target_protein,
            "on_target_days": on_target_days,
            "protein_hit_days": protein_hit_days,
            "avg_by_slot": {
                slot: {"kcal": round(values["kcal"], 2), "count": int(values["count"])}
                for slot, values in by_slot.items()
            },
            "macro_ratio": macro_ratio,
            "series": series,
        }
