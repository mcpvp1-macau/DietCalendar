"""餐食与媒体路由占位。"""

from fastapi import APIRouter

from app.schemas import MealOut, MealPatch

router = APIRouter(tags=["餐食"])


@router.post("/api/meals")
async def create_meal() -> dict[str, str]:
    """创建餐食占位接口。"""
    raise NotImplementedError


@router.get("/api/meals")
async def list_meals() -> list[MealOut]:
    """获取餐食列表占位接口。"""
    raise NotImplementedError


@router.get("/api/meals/{meal_id}")
async def get_meal(meal_id: int) -> MealOut:
    """获取单条餐食占位接口。"""
    raise NotImplementedError


@router.patch("/api/meals/{meal_id}")
async def patch_meal(meal_id: int, payload: MealPatch) -> MealOut:
    """修改餐食占位接口。"""
    raise NotImplementedError


@router.delete("/api/meals/{meal_id}")
async def delete_meal(meal_id: int) -> dict[str, bool]:
    """删除餐食占位接口。"""
    raise NotImplementedError


@router.get("/api/media/{path:path}")
async def get_media(path: str) -> object:
    """获取媒体占位接口。"""
    raise NotImplementedError
