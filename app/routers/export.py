"""CSV 导出路由。"""

import csv
import io
from contextlib import closing
from datetime import datetime

from fastapi import APIRouter, Depends
from fastapi.responses import Response

from app import db
from app.auth import require_user
from app.config import settings

router = APIRouter(tags=["导出"], dependencies=[Depends(require_user)])


@router.get("/api/export.csv")
async def export_csv() -> Response:
    """按餐食时间升序导出所有未软删除条目。"""
    output = io.StringIO(newline="")
    writer = csv.writer(output, lineterminator="\n")
    writer.writerow(
        ["日期", "时间", "餐段", "食物", "克数", "热量kcal", "蛋白g", "脂肪g", "碳水g", "识别名", "置信度", "是否手工修改"]
    )
    with closing(db.connect()) as conn:
        rows = conn.execute(
            """SELECT m.eaten_at, m.slot, i.name_norm, i.name_raw, i.grams,
                      i.kcal, i.protein, i.fat, i.carb, i.confidence, i.user_edited
               FROM meals m JOIN items i ON i.meal_id=m.id
               WHERE m.deleted_at IS NULL
               ORDER BY m.eaten_at ASC, m.id ASC, i.id ASC"""
        ).fetchall()
        for row in rows:
            eaten_at = str(row["eaten_at"])
            day, _, time_text = eaten_at.partition("T")
            writer.writerow(
                [
                    day,
                    time_text[:8],
                    row["slot"] or "",
                    row["name_norm"] or row["name_raw"],
                    row["grams"],
                    row["kcal"],
                    row["protein"],
                    row["fat"],
                    row["carb"],
                    row["name_raw"] or "",
                    row["confidence"],
                    "是" if row["user_edited"] else "否",
                ]
            )
    try:
        from zoneinfo import ZoneInfo

        today = datetime.now(ZoneInfo(settings.tz)).date()
    except Exception:
        today = datetime.now().date()
    filename = f"dietcal-{today:%Y%m%d}.csv"
    content = ("\ufeff" + output.getvalue()).encode("utf-8")
    return Response(
        content=content,
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )
