"""数据库连接与初始化占位。"""

SCHEMA = """-- 下一轮填写 SQLite 建表语句。"""


def get_conn() -> object:
    """获取数据库连接。"""
    raise NotImplementedError


def init_db() -> None:
    """初始化数据库结构。"""
    raise NotImplementedError
