"""单用户口令与 HMAC 会话鉴权。"""

import hashlib
import hmac
import logging
import time

from fastapi import HTTPException, Request

from app.config import settings


COOKIE_NAME = "dc_session"
SESSION_TTL = 30 * 24 * 60 * 60
TAILSCALE_USER_HEADER = "Tailscale-User-Login"
logger = logging.getLogger(__name__)


def validate_security_settings() -> None:
    """启动时拒绝没有会话密钥或登录口令的配置。"""
    if not settings.app_secret:
        raise RuntimeError("APP_SECRET 不能为空")
    if not settings.passcode:
        raise RuntimeError("PASSCODE 不能为空")


def sign_session(ts: int) -> str:
    """为时间戳签发 v1 HMAC 会话令牌。"""
    validate_security_settings()
    message = f"v1:{int(ts)}"
    signature = hmac.new(
        settings.app_secret.encode("utf-8"), message.encode("utf-8"), hashlib.sha256
    ).hexdigest()
    return f"{int(ts)}.{signature}"


def verify_session(value: str) -> bool:
    """校验签名与 30 天有效期，签名比较使用常量时间比较。"""
    if not settings.app_secret or not isinstance(value, str):
        return False
    try:
        timestamp_text, signature = value.rsplit(".", 1)
        timestamp = int(timestamp_text)
    except (ValueError, TypeError):
        return False

    message = f"v1:{timestamp}"
    expected = hmac.new(
        settings.app_secret.encode("utf-8"), message.encode("utf-8"), hashlib.sha256
    ).hexdigest()
    valid_signature = hmac.compare_digest(expected, signature)
    now = int(time.time())
    valid_age = 0 <= now - timestamp <= SESSION_TTL
    return valid_signature and valid_age


def require_user(request: Request) -> None:
    """FastAPI 依赖：要求有效会话 Cookie。"""
    tailscale_user = request.headers.get(TAILSCALE_USER_HEADER)
    if tailscale_user:
        logger.info("Tailscale 用户: %s", tailscale_user)
    if not verify_session(request.cookies.get(COOKIE_NAME, "")):
        raise HTTPException(status_code=401, detail="Not authenticated")


def check_passcode(passcode: str) -> bool:
    """以常量时间比较校验登录口令。"""
    if not settings.passcode:
        return False
    return hmac.compare_digest(passcode, settings.passcode)
