"""视觉模型服务占位。"""

from pathlib import Path
from typing import Any


def estimate(image_path: Path) -> dict[str, Any]:
    """调用 Ollama 视觉接口估计餐食内容。"""
    raise NotImplementedError
