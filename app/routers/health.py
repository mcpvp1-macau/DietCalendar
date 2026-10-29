"""健康检查路由。"""

from fastapi import APIRouter

router = APIRouter(tags=["健康检查"])


@router.get("/healthz")
def healthz() -> dict[str, bool]:
    """返回应用健康状态。"""
    return {"ok": True}
