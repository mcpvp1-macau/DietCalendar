"""图片方向修正和 JPEG 转换。"""

from pathlib import Path

from PIL import Image, ImageOps
from pillow_heif import register_heif_opener

register_heif_opener()


class ImageError(RuntimeError):
    """图片处理失败。"""


def to_jpeg(src: Path, dst: Path, max_side: int = 1024) -> None:
    """转正、缩放并保存为 JPEG。"""
    try:
        if max_side <= 0:
            raise ValueError("最大边长必须大于零")
        with Image.open(src) as original:
            image = ImageOps.exif_transpose(original).convert("RGB")
            image.thumbnail((max_side, max_side), Image.Resampling.LANCZOS)
            image.save(dst, format="JPEG", quality=85, optimize=True)
    except Exception as exc:
        raise ImageError("图片处理失败：{}".format(exc)) from exc


def thumbnail(src: Path, dst: Path, max_side: int = 400) -> None:
    """生成缩略图。"""
    to_jpeg(src, dst, max_side)
