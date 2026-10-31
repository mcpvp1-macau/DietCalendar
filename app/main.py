"""饮食日历应用入口、登录与路由装配。"""

from contextlib import asynccontextmanager
import asyncio
import hashlib
import json
import logging
from pathlib import Path
import time

from fastapi import FastAPI, Form, HTTPException, Request
from fastapi.responses import HTMLResponse, JSONResponse, RedirectResponse, Response
from fastapi.staticfiles import StaticFiles

from app import db
from app.auth import (
    COOKIE_NAME,
    check_passcode,
    clear_failures,
    is_locked,
    require_user,
    register_failure,
    sign_session,
    validate_security_settings,
)
from app.config import settings
from app.routers.calendar import router as calendar_router
from app.routers.export import router as export_router
from app.routers.backup import router as backup_router
from app.routers.expenditure import router as expenditure_router
from app.routers.foods import router as foods_router
from app.routers.meals import router as meals_router
from app.routers.pantry import router as pantry_router
from app.routers.stats import router as stats_router


PUBLIC_PATHS = {"/healthz", "/login", "/logout", "/favicon.ico", "/sw.js"}
logger = logging.getLogger("uvicorn.error")


@asynccontextmanager
async def lifespan(_: FastAPI):
    """在应用启动时校验密钥并初始化数据库。"""
    validate_security_settings()
    db.init_db()
    from app.routers.meals import start_watchdog, recover_interrupted
    recover_interrupted()
    stop_watchdog = start_watchdog()
    try:
        yield
    finally:
        stop_watchdog.set()


def _is_public(path: str) -> bool:
    return path in PUBLIC_PATHS or path.startswith("/static/")


def create_app() -> FastAPI:
    """创建并装配 FastAPI 应用。"""
    application = FastAPI(title="饮食日历", lifespan=lifespan)

    # Restore and snapshot must not overlap other HTTP operations that modify data.
    condition = asyncio.Condition()
    readers = 0
    writer = False
    waiting_writers = 0

    @application.middleware("http")
    async def backup_gate(request: Request, call_next):
        nonlocal readers, writer, waiting_writers
        exclusive = request.method == "POST" and request.url.path in {"/api/backup", "/api/backup/import"}
        async with condition:
            if exclusive:
                waiting_writers += 1
                try:
                    await condition.wait_for(lambda: not writer and readers == 0)
                    writer = True
                finally:
                    waiting_writers -= 1
                    condition.notify_all()
            else:
                await condition.wait_for(lambda: not writer and waiting_writers == 0)
                readers += 1
        try:
            return await call_next(request)
        finally:
            async with condition:
                if exclusive:
                    writer = False
                else:
                    readers -= 1
                condition.notify_all()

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

    static_dir = Path(__file__).parent / "static"

    def server_build() -> str:
        """计算服务端静态资源构建号，排除 JS 中的构建号占位符。"""
        digest = hashlib.sha256()
        for name in ("styles.css", "sw.js", "app.js"):
            content = (static_dir / name).read_bytes()
            if name == "app.js":
                content = content.replace(b"__BUILD__", b"")
            digest.update(content)
        return digest.hexdigest()[:8]

    @application.get("/healthz")
    async def healthz() -> dict[str, object]:
        # build 是服务端构建号；客户端显示其正在执行的 JS 中的构建号。
        return {"ok": True, "db": True, "model": settings.vision_model, "build": server_build()}

    @application.post("/api/debug/geometry")
    async def debug_geometry(request: Request) -> dict[str, bool]:
        payload = await request.json()
        logger.info("GEOM %s", json.dumps(payload))
        return {"ok": True}

    @application.get("/login", response_class=HTMLResponse)
    async def login_form() -> str:
        return _login_page()

    @application.post("/login")
    async def login(request: Request, passcode: str = Form(...)) -> Response:
        source_ip = request.client.host if request.client else "unknown"
        if is_locked(source_ip):
            return HTMLResponse(
                _login_page("尝试过多，请稍后再试"),
                status_code=429,
                headers={"Retry-After": "60"},
            )
        if not check_passcode(passcode):
            register_failure(source_ip)
            return HTMLResponse(_login_page("口令不对，再试一次"), status_code=401)
        clear_failures(source_ip)
        response = RedirectResponse("/", status_code=303)
        response.set_cookie(
            COOKIE_NAME,
            sign_session(time.time_ns() // 1_000_000_000),
            max_age=30 * 24 * 60 * 60,
            httponly=True,
            samesite="lax",
            secure=request.url.scheme == "https",
            path="/",
        )
        return response

    @application.post("/logout")
    async def logout() -> RedirectResponse:
        response = RedirectResponse("/login", status_code=303)
        response.delete_cookie(COOKIE_NAME, path="/")
        return response

    application.include_router(meals_router)
    application.include_router(calendar_router)
    application.include_router(expenditure_router)
    application.include_router(stats_router)
    application.include_router(foods_router)
    application.include_router(pantry_router)
    application.include_router(export_router)
    application.include_router(backup_router)

    @application.api_route("/static/sw.js", methods=["GET", "HEAD"])
    @application.api_route("/sw.js", methods=["GET", "HEAD"])
    async def service_worker() -> Response:
        script = (static_dir / "sw.js").read_text(encoding="utf-8")
        script = script.replace("__CACHE_VERSION__", server_build())
        return Response(script, media_type="application/javascript", headers={
            "Cache-Control": "no-cache, no-store, must-revalidate",
            "Service-Worker-Allowed": "/",
            "Pragma": "no-cache",
        })

    @application.api_route("/static/app.js", methods=["GET", "HEAD"])
    async def app_script() -> Response:
        script = (static_dir / "app.js").read_text(encoding="utf-8")
        script = script.replace("const BUILD='__BUILD__';", f"const BUILD='{server_build()}';")
        return Response(script, media_type="application/javascript", headers={"Cache-Control": "no-cache"})

    application.mount("/static", StaticFiles(directory=static_dir), name="static")
    application.mount("/", StaticFiles(directory=static_dir, html=True), name="frontend")
    return application


app = create_app()


def _login_page(error: str | None = None) -> str:
    """返回不依赖外部资源的响应式登录页。"""
    error_markup = (
        f'<p class="error" role="status" aria-live="polite">{error}</p>'
        if error
        else '<p class="error" role="status" aria-live="polite" hidden></p>'
    )
    shake = " shake" if error else ""
    return f"""<!doctype html>
<html lang="zh-CN">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width,initial-scale=1,viewport-fit=cover">
  <title>饮食日历</title>
  <style>
    :root {{ color-scheme: dark; }}
    * {{ box-sizing: border-box; }}
    html, body {{ margin: 0; min-width: 320px; min-height: 100%; }}
    body {{
      min-height: 100svh;
      background: linear-gradient(145deg, #0f1512 0%, #182420 100%);
      color: #f2f7f2;
      font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", sans-serif;
    }}
    .shell {{
      width: 100%;
      min-height: 100svh;
      display: grid;
      place-items: center;
      padding: max(24px, env(safe-area-inset-top))
               max(16px, env(safe-area-inset-right))
               max(24px, env(safe-area-inset-bottom))
               max(16px, env(safe-area-inset-left));
      overflow: auto;
    }}
    .card {{
      width: min(100%, 360px);
      padding: 32px 24px 24px;
      border: 1px solid rgba(210, 235, 217, .12);
      border-radius: 20px;
      background: rgba(27, 43, 35, .94);
      box-shadow: 0 20px 60px rgba(0, 0, 0, .32);
      text-align: center;
    }}
    .shake {{ animation: shake .3s ease-in-out; }}
    @keyframes shake {{
      0%, 100% {{ transform: translateX(0); }}
      25% {{ transform: translateX(-7px); }}
      75% {{ transform: translateX(7px); }}
    }}
    .icon {{
      width: 64px;
      height: 64px;
      display: grid;
      place-items: center;
      margin: 0 auto 18px;
      border-radius: 50%;
      background: #d4e9cf;
      color: #163322;
      font-size: 32px;
    }}
    h1 {{ margin: 0; font-size: 25px; line-height: 1.25; letter-spacing: .02em; }}
    .subtitle {{ margin: 9px 0 28px; color: #bed0c0; font-size: 13px; line-height: 1.5; }}
    .pin-area {{ position: relative; width: 100%; margin: 0 auto 22px; }}
    .pin-boxes {{
      display: flex;
      justify-content: center;
      gap: 8px;
      pointer-events: none;
    }}
    .pin-box {{
      width: 44px;
      height: 44px;
      flex: 0 0 44px;
      display: grid;
      place-items: center;
      border: 1px solid #5c7563;
      border-radius: 11px;
      background: #122019;
      color: #f2f7f2;
      font-size: 24px;
      line-height: 1;
    }}
    .pin-box.filled {{ border-color: #b8d7b6; background: #41624b; }}
    .pin-input {{
      position: absolute;
      inset: 0;
      width: 100%;
      height: 100%;
      border: 0;
      outline: 0;
      opacity: 0;
      cursor: text;
      caret-color: transparent;
    }}
    .pin-area:focus-within .pin-box {{ border-color: #d4e9cf; box-shadow: 0 0 0 2px rgba(212, 233, 207, .2); }}
    .error {{ min-height: 20px; margin: 0 0 12px; color: #ffb4ab; font-size: 13px; line-height: 1.5; }}
    .enter {{
      width: 100%;
      min-height: 44px;
      border: 0;
      border-radius: 12px;
      background: #d4e9cf;
      color: #163322;
      font: inherit;
      font-weight: 700;
      cursor: pointer;
    }}
    .enter:focus-visible {{ outline: 3px solid #fff; outline-offset: 2px; }}
    .hint {{ margin: 18px 0 0; color: #aec3b1; font-size: 12px; line-height: 1.5; }}
    @media (max-height: 500px) {{ .shell {{ place-items: start center; }} .card {{ margin: 12px 0; }} }}
  </style>
</head>
<body>
  <main class="shell">
    <section class="card{shake}" aria-labelledby="login-title">
      <div class="icon" aria-hidden="true">🍚</div>
      <h1 id="login-title">饮食日历</h1>
      <p class="subtitle">本地记录 · 照片不出这台机器</p>
      <form method="post" action="/login" id="login-form">
        <div class="pin-area" id="pin-area">
          <div class="pin-boxes" aria-hidden="true">
            <span class="pin-box"></span><span class="pin-box"></span>
            <span class="pin-box"></span><span class="pin-box"></span>
          </div>
          <input class="pin-input" id="passcode" name="passcode" type="tel"
                 inputmode="numeric" pattern="[0-9]*" maxlength="4" autofocus required
                 aria-label="4位数字口令" autocomplete="off">
        </div>
        {error_markup}
        <button class="enter" type="submit">进入</button>
      </form>
      <p class="hint">保存在本机的登录状态 30 天</p>
    </section>
  </main>
  <script>
    (() => {{
      const form = document.getElementById('login-form');
      const input = document.getElementById('passcode');
      const boxes = [...document.querySelectorAll('.pin-box')];
      const sync = () => {{
        const value = input.value.replace(/[^0-9]/g, '').slice(0, 4);
        if (input.value !== value) input.value = value;
        boxes.forEach((box, index) => {{
          box.textContent = value[index] ? '•' : '';
          box.classList.toggle('filled', Boolean(value[index]));
        }});
        if (value.length === 4) form.submit();
      }};
      input.addEventListener('input', sync);
      document.getElementById('pin-area').addEventListener('click', () => input.focus());
      input.focus();
      sync();
    }})();
  </script>
</body>
</html>"""
