"""图片处理服务占位。"""

from pathlib import Path


def to_jpeg(image_path: Path) -> Path:
    """将图片转为 JPEG。"""
    raise NotImplementedError


def thumbnail(image_path: Path, max_side: int = 1024) -> Path:
    """生成长边不超过 1024 像素的缩略图。"""
    raise NotImplementedError
