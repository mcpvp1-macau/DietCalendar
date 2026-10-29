"""营养计算服务占位。"""

from typing import Any


def match_food(name: str) -> dict[str, Any]:
    """匹配标准食物。"""
    raise NotImplementedError


def compute_items(items: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """计算条目营养数据。"""
    raise NotImplementedError


def round5(value: float) -> int:
    """将数值取整到 5 的倍数。"""
    raise NotImplementedError
