"""食物库搜索与自定义食物路由。"""

import sqlite3
from contextlib import closing

from fastapi import APIRouter, Depends, HTTPException, Query

from app import db
from app.auth import require_user
from app.schemas import FoodCreate, FoodRecord, FoodSearchItem

router = APIRouter(tags=["食物"], dependencies=[Depends(require_user)])


@router.get("/api/foods/search")
async def search_foods(q: str = "", limit: int = Query(default=20, ge=1, le=50)) -> dict[str, list[FoodSearchItem]]:
    """按名称匹配程度、名称长度和 ID 确定搜索结果顺序。"""
    if not q:
        return {"items": []}
    contains = f"%{q}%"
    with closing(db.connect()) as conn:
        rows = conn.execute(
            """SELECT id, name, category, kcal100, protein100, default_g
               FROM foods
               WHERE retired=0 AND (name LIKE ? OR alias LIKE ?)
               ORDER BY CASE
                          WHEN name = ? THEN 0
                          WHEN name LIKE ? THEN 1
                          WHEN name LIKE ? THEN 2
                          WHEN alias LIKE ? THEN 3
                        END,
                        LENGTH(name) ASC, id ASC
               LIMIT ?""",
            (contains, contains, q, f"{q}%", contains, contains, limit),
        ).fetchall()
        return {
            "items": [
                {
                    "id": row["id"],
                    "name": row["name"],
                    "category": row["category"],
                    "kcal100": row["kcal100"],
                    "protein100": row["protein100"],
                    "default_g": row["default_g"],
                }
                for row in rows
            ]
        }


@router.post("/api/foods", status_code=201)
async def create_food(payload: FoodCreate) -> FoodRecord:
    """新增一条自定义食物，名称重复返回 409。"""
    with closing(db.connect()) as conn:
        try:
            with conn:
                cursor = conn.execute(
                    """INSERT INTO foods
                       (name, alias, category, kcal100, protein100, fat100, carb100,
                        fiber100, default_g, source, verified)
                       VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, 'custom', 0)""",
                    (
                        payload.name,
                        payload.alias,
                        payload.category,
                        payload.kcal100,
                        payload.protein100,
                        payload.fat100,
                        payload.carb100,
                        payload.fiber100,
                        payload.default_g,
                    ),
                )
        except sqlite3.IntegrityError as exc:
            raise HTTPException(status_code=409, detail="食物名称已存在") from exc
        row = conn.execute("SELECT * FROM foods WHERE id=?", (cursor.lastrowid,)).fetchone()
        return {
            "id": row["id"],
            "name": row["name"],
            "alias": row["alias"] or "",
            "category": row["category"],
            "kcal100": row["kcal100"],
            "protein100": row["protein100"],
            "fat100": row["fat100"],
            "carb100": row["carb100"],
            "fiber100": row["fiber100"] or 0,
            "default_g": row["default_g"],
        }
