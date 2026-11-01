"""接口数据模型。"""

from datetime import date, datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


class ItemIn(BaseModel):
    """食物条目录入模型。"""

    id: int | None = None
    source_photo_id: int | None = None
    name: str | None = None
    name_raw: str | None = None
    name_norm: str | None = None
    grams: float = 0
    method: str = ""
    food_id: int | None = None
    pantry_id: int | None = None
    kcal: float | None = None
    protein: float | None = None
    fat: float | None = None
    carb: float | None = None
    per100_override: dict[str, float] | None = None
    manual: bool = False
    user_edited: int = 0
    rough: bool = False
    rough_category: str | None = None
    rough_match_food_id: int | None = None
    rough_match_name: str | None = None
    is_oil: bool = False
    confidence: float | None = None
    model_config = ConfigDict(extra="ignore")


class ItemOut(ItemIn):
    """食物条目输出模型。"""

    manual: int = 0

    kcal: float = 0
    protein: float = 0
    fat: float = 0
    carb: float = 0
    id: int | None = None
    is_oil: int = 0
    user_edited: int = 0
    category: str = ""
    thumb_url: str | None = None
    possible_duplicate: bool = False
    per100: dict[str, float] | None = None
    hasPer100: bool = False


class PhotoOut(BaseModel):
    id: int
    photo_url: str
    thumb_url: str | None = None
    view_url: str | None = None
    processing_at: str | None = None
    processing_seconds: int | None = None
    winning_variant: str | None = None
    position: int
    role: Literal["recognize", "archive"]
    status: str
    result_count: int
    contribution_kcal: float
    error: str = ""


class PhotoRole(BaseModel):
    role: str


class MealOut(BaseModel):
    """餐食输出模型。"""

    id: int
    status: str
    eaten_at: datetime | None = None
    slot: str | None = None
    photo_key: str | None = None
    thumb_key: str | None = None
    note: str = ""
    oil_mode: Literal["auto", "manual", "off"] = "auto"
    est_kcal: float | None = None
    est_kcal_low: float | None = None
    est_kcal_high: float | None = None
    est_protein: float | None = None
    photos: list[PhotoOut] = []
    items: list[ItemOut] = []
    summary: dict[str, float] = Field(default_factory=dict)


class MealPatch(BaseModel):
    """餐食修改模型。"""

    eaten_at: datetime | None = None
    slot: str | None = None
    note: str | None = None
    items: list[ItemIn] | None = None
    oil_mode: Literal["auto", "manual", "off"] | None = None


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


class FoodCreate(BaseModel):
    """自定义食物录入模型。"""

    name: str = Field(min_length=1)
    category: str = Field(min_length=1)
    kcal100: float
    protein100: float
    fat100: float
    carb100: float
    fiber100: float = 0
    default_g: int = Field(default=100, gt=0)
    alias: str = ""


class FoodSearchItem(BaseModel):
    """食物搜索结果模型。"""

    id: int
    name: str
    category: str
    kcal100: float
    protein100: float
    default_g: int


class FoodRecord(BaseModel):
    """新增食物返回模型。"""

    id: int
    name: str
    alias: str = ""
    category: str
    kcal100: float
    protein100: float
    fat100: float
    carb100: float
    fiber100: float = 0
    default_g: int = 100


class TargetIn(BaseModel):
    """每日目标写入模型。"""

    kcal: float = Field(gt=0, le=6000)
    protein_g: float | None = Field(default=None, ge=40, le=300)
    carb_g: float | None = None
    fat_g: float | None = None
    deficit_kcal: float = Field(default=500, ge=200, le=1500)


class TargetOut(BaseModel):
    """每日目标返回模型。"""

    kcal: float
    protein_g: float
    carb_g: float
    fat_g: float
    effective_from: date
    deficit_kcal: float = 500


class QuickItem(BaseModel):
    pantry_id: int | None = None
    food_id: int | None = None
    name: str | None = None
    grams: float = Field(gt=0)
    method: str = ""
    is_oil: bool = False
    kcal: float | None = Field(default=None, ge=0)
    protein: float | None = Field(default=None, ge=0)
    fat: float | None = Field(default=None, ge=0)
    carb: float | None = Field(default=None, ge=0)


class QuickMeal(BaseModel):
    eaten_at: datetime | None = None
    slot: str | None = None
    note: str = ''
    items: list[QuickItem] = Field(min_length=1)
