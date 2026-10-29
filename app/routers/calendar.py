"""日历路由占位。"""

from fastapi import APIRouter

from app.schemas import CalendarDay

router = APIRouter(tags=["日历"])


@router.get("/api/calendar")
async def get_calendar(month: str | None = None) -> list[CalendarDay]:
    """获取日历占位接口。"""
    raise NotImplementedError
