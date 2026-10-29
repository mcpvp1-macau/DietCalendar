"""单用户口令与 HMAC 会话鉴权。"""

import hashlib
import hmac
import logging
import time
from typing import Final

from fastapi import HTTPException, Request

from app.config import settings


COOKIE_NAME = "dc_session"
SESSION_TTL = 30 * 24 * 60 * 60
TAILSCALE_USER_HEADER = "Tailscale-User-Login"
MAX_FAILURES: Final = 5
LOCK_SECONDS: Final = 60
logger = logging.getLogger(__name__)

# 进程内的简单防爆破状态；重启进程后失效是预期行为。
_failures: dict[str, tuple[int, float]] = {}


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
    if (
        not isinstance(passcode, str)
        or not 4 <= len(passcode) <= 12
        or not passcode.isascii()
        or not passcode.isdigit()
        or not settings.passcode
    ):
        return False
    return hmac.compare_digest(passcode, settings.passcode)


def register_failure(ip: str) -> None:
    """记录一次失败登录，并在达到阈值时锁定来源 IP。"""
    now = time.monotonic()
    state = _failures.get(ip)
    if state is None:
        count = 0
        locked_until = 0.0
    else:
        count, locked_until = state
        if locked_until and locked_until <= now:
            count = 0
            locked_until = 0.0
    count += 1
    if count >= MAX_FAILURES:
        locked_until = now + LOCK_SECONDS
    _failures[ip] = (count, locked_until)


def is_locked(ip: str) -> bool:
    """返回来源 IP 是否仍处于失败登录锁定期。"""
    state = _failures.get(ip)
    if state is None:
        return False
    count, locked_until = state
    now = time.monotonic()
    if locked_until > now:
        return True
    if count >= MAX_FAILURES:
        _failures.pop(ip, None)
    return False


def clear_failures(ip: str) -> None:
    """清除来源 IP 的失败登录记录。"""
    _failures.pop(ip, None)
