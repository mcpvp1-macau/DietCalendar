"""饮食日历应用入口与路由装配。"""

from pathlib import Path

from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles

from app.routers.calendar import router as calendar_router
from app.routers.export import router as export_router
from app.routers.foods import router as foods_router
from app.routers.health import router as health_router
from app.routers.meals import router as meals_router
from app.routers.stats import router as stats_router


def create_app() -> FastAPI:
    """创建并装配 FastAPI 应用。"""
    application = FastAPI(title="饮食日历")
    application.include_router(health_router)
    application.include_router(meals_router)
    application.include_router(calendar_router)
    application.include_router(stats_router)
    application.include_router(foods_router)
    application.include_router(export_router)

    static_dir = Path(__file__).parent / "static"
    application.mount("/static", StaticFiles(directory=static_dir), name="static")
    application.mount("/media", StaticFiles(directory="/data/photos", check_dir=False), name="media")
    application.mount("/", StaticFiles(directory=static_dir, html=True), name="frontend")
    return application


app = create_app()
