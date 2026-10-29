"""单用户会话鉴权占位。"""


def require_user() -> str:
    """校验当前请求用户。"""
    raise NotImplementedError


def sign_session(user: str) -> str:
    """签发会话令牌。"""
    raise NotImplementedError


def verify_session(token: str) -> str:
    """校验会话令牌。"""
    raise NotImplementedError
