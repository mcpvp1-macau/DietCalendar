"""饮食日历应用入口、登录与路由装配。"""

from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, Form, HTTPException, Request
from fastapi.responses import HTMLResponse, JSONResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles

from app import db
from app.auth import (
    COOKIE_NAME,
    check_passcode,
    require_user,
    sign_session,
    validate_security_settings,
)
from app.config import settings
from app.routers.calendar import router as calendar_router
from app.routers.export import router as export_router
from app.routers.foods import router as foods_router
from app.routers.meals import router as meals_router
from app.routers.stats import router as stats_router


PUBLIC_PATHS = {"/healthz", "/login", "/favicon.ico"}


@asynccontextmanager
async def lifespan(_: FastAPI):
    """在应用启动时校验密钥并初始化数据库。"""
    validate_security_settings()
    db.init_db()
    yield


def _is_public(path: str) -> bool:
    return path in PUBLIC_PATHS or path.startswith("/static/")


def create_app() -> FastAPI:
    """创建并装配 FastAPI 应用。"""
    application = FastAPI(title="饮食日历", lifespan=lifespan)

    @application.middleware("http")
    async def auth_middleware(request: Request, call_next):
        if not _is_public(request.url.path):
            try:
                require_user(request)
            except HTTPException:
                if request.url.path.startswith("/api/"):
                    return JSONResponse({"detail": "Not authenticated"}, status_code=401)
                return RedirectResponse("/login", status_code=302)
        return await call_next(request)

    @application.get("/healthz")
    async def healthz() -> dict[str, object]:
        return {"ok": True, "db": True, "model": settings.vision_model}

    @application.get("/login", response_class=HTMLResponse)
    async def login_form() -> str:
        return """<!doctype html>
<html lang="zh-CN"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>登录</title></head>
<body><form method="post" action="/login"><label>口令 <input type="password" name="passcode" autofocus required></label><button type="submit">登录</button></form></body></html>"""

    @application.post("/login")
    async def login(request: Request, passcode: str = Form(...)) -> RedirectResponse:
        if not check_passcode(passcode):
            return HTMLResponse("登录口令错误", status_code=401)
        response = RedirectResponse("/", status_code=303)
        response.set_cookie(
            COOKIE_NAME,
            sign_session(__import__("time").time_ns() // 1_000_000_000),
            max_age=30 * 24 * 60 * 60,
            httponly=True,
            samesite="lax",
            secure=request.url.scheme == "https",
            path="/",
        )
        return response

    application.include_router(meals_router)
    application.include_router(calendar_router)
    application.include_router(stats_router)
    application.include_router(foods_router)
    application.include_router(export_router)

    static_dir = Path(__file__).parent / "static"
    application.mount("/static", StaticFiles(directory=static_dir), name="static")
    application.mount("/", StaticFiles(directory=static_dir, html=True), name="frontend")
    return application


app = create_app()
