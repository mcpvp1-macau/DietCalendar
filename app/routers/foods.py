"""食物库路由占位。"""

from fastapi import APIRouter

from app.schemas import FoodOut, ItemIn

router = APIRouter(tags=["食物"])


@router.get("/api/foods/search")
async def search_foods(q: str = "") -> list[FoodOut]:
    """搜索食物占位接口。"""
    raise NotImplementedError


@router.post("/api/foods")
async def create_food(payload: ItemIn) -> FoodOut:
    """新增食物占位接口。"""
    raise NotImplementedError
