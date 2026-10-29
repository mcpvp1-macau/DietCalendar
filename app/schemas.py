"""接口数据模型占位。"""

from datetime import date, datetime

from pydantic import BaseModel


class ItemIn(BaseModel):
    """食物条目录入模型。"""

    name: str
    grams: float = 0


class ItemOut(ItemIn):
    """食物条目输出模型。"""

    kcal: float = 0
    protein: float = 0
    fat: float = 0
    carb: float = 0


class MealOut(BaseModel):
    """餐食输出模型。"""

    id: int
    status: str
    eaten_at: datetime | None = None
    items: list[ItemOut] = []


class MealPatch(BaseModel):
    """餐食修改模型。"""

    note: str | None = None
    items: list[ItemIn] | None = None


class CalendarDay(BaseModel):
    """日历单日模型。"""

    day: date
    kcal: float = 0
    protein: float = 0
    meals: list[MealOut] = []


class FoodOut(BaseModel):
    """食物库输出模型。"""

    id: int
    name: str
    alias: str | None = None
    category: str | None = None


class StatsOut(BaseModel):
    """统计输出模型。"""

    avg_kcal: float = 0
    protein_avg: float = 0
    target_days: int = 0
