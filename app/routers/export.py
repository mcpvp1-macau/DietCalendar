"""导出路由占位。"""

from fastapi import APIRouter

router = APIRouter(tags=["导出"])


@router.get("/api/export.csv")
async def export_csv() -> object:
    """导出 CSV 占位接口。"""
    raise NotImplementedError
