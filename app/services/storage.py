"""照片存储服务占位。"""

from pathlib import Path
from typing import BinaryIO


def save_photo(file: BinaryIO, filename: str) -> tuple[str, str]:
    """保存原图并返回原图与缩略图键。"""
    raise NotImplementedError


def photo_path(key: str) -> Path:
    """根据照片键返回本地路径。"""
    raise NotImplementedError
