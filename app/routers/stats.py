"""统计路由占位。"""

from fastapi import APIRouter

from app.schemas import StatsOut

router = APIRouter(tags=["统计"])


@router.get("/api/stats")
async def get_stats(from_date: str | None = None, to_date: str | None = None) -> StatsOut:
    """获取统计占位接口。"""
    raise NotImplementedError
