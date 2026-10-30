"""照片上传、转码与本地存储。"""

import os
import logging
import uuid
from datetime import datetime
from io import BytesIO
from pathlib import Path
from tempfile import TemporaryDirectory, gettempdir

from PIL import Image, ImageOps, ImageCms, UnidentifiedImageError

from app.services import images


class StorageError(ValueError):
    """上传文件不符合存储约束。"""


DATA_DIR = Path(os.environ.get("DATA_DIR", "/data"))
MAX_UPLOAD_BYTES = 20 * 1024 * 1024
VLM_SIZE = 1024
VLM_QUALITY = 92
ALLOWED_EXTENSIONS = {".jpg", ".jpeg", ".heic", ".png", ".webp"}


def remove_photo_files(keys) -> tuple[int, int]:
    """Remove only photo variants inside the photo directory after a DB commit."""
    root = (DATA_DIR / "photos").resolve()
    candidates = set()
    failed = 0
    for key in filter(None, keys):
        relative = Path(key)
        if relative.is_absolute() or ".." in relative.parts:
            logging.getLogger("uvicorn.error").warning("拒绝删除不安全的照片路径: %s", key)
            failed += 1
            continue
        name = relative.stem
        for suffix in ("_t", "_vlm", "_orig"):
            if name.endswith(suffix):
                name = name[:-len(suffix)]
                break
        paths = [relative, relative.with_name(name + ".jpg"),
                 relative.with_name(name + "_t.jpg"), relative.with_name(name + "_vlm.jpg")]
        paths.extend(relative.with_name(name + "_orig" + ext) for ext in ALLOWED_EXTENSIONS)
        for path in paths:
            candidate = (root / path).resolve()
            if not candidate.is_relative_to(root) or candidate == root:
                logging.getLogger("uvicorn.error").warning("拒绝删除不安全的照片路径: %s", root / path)
                failed += 1
                continue
            candidates.add(candidate)
    removed = 0
    for candidate in candidates:
        try:
            candidate.unlink()
            removed += 1
        except FileNotFoundError:
            pass
        except OSError:
            failed += 1
            logging.getLogger("uvicorn.error").warning("删除照片文件失败: %s", candidate, exc_info=True)
    return removed, failed


def _detect_extension(data: bytes) -> str:
    """按文件签名识别允许的图片类型。"""
    if data.startswith(b"\xff\xd8\xff"):
        return ".jpg"
    if data.startswith(b"\x89PNG\r\n\x1a\n"):
        return ".png"
    if len(data) >= 12 and data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return ".webp"
    if len(data) >= 12 and data[4:8] == b"ftyp":
        brand = data[8:12].lower()
        compatible = [data[pos : pos + 4].lower() for pos in range(16, len(data) - 3, 4)]
        if brand in {b"heic", b"heix", b"hevc", b"hevx", b"mif1", b"msf1"} or any(
            item in {b"heic", b"heix", b"hevc", b"hevx"} for item in compatible
        ):
            return ".heic"
    raise StorageError("仅支持 JPG、HEIC、PNG、WEBP 图片")


def save_upload(data: bytes, when: datetime) -> tuple[str, str]:
    """保存压缩归档图并生成展示图和缩略图，返回图片键和缩略图键。"""
    if len(data) > MAX_UPLOAD_BYTES:
        raise StorageError("图片不能大于 20 MB")
    extension = _detect_extension(data)
    day = when.strftime("%Y/%m/%d")
    stem = uuid.uuid4().hex
    directory = DATA_DIR / "photos" / day
    directory.mkdir(parents=True, exist_ok=True)

    display = directory / f"{stem}.jpg"
    thumb = directory / f"{stem}_t.jpg"
    try:
        with Image.open(BytesIO(data)) as source:
            image = ImageOps.exif_transpose(source).convert("RGB")
            image.thumbnail((2048, 2048), Image.Resampling.LANCZOS)
    except (UnidentifiedImageError, OSError, ValueError, SyntaxError):
        (directory / f"{stem}_orig{extension}").write_bytes(data)
    else:
        image.save(directory / f"{stem}_orig.jpg", format="JPEG", quality=90, optimize=True)
    # 展示图仍从原始上传生成，避免二次 JPEG 编码。
    with TemporaryDirectory() as temporary:
        source_path = Path(temporary) / f"upload{extension}"
        source_path.write_bytes(data)
        images.to_jpeg(source_path, display, max_side=1024)
    images.thumbnail(display, thumb, max_side=400)
    key = f"{day}/{stem}.jpg"
    encode_vlm(data, directory / f"{stem}_vlm.jpg", VLM_SIZE, VLM_QUALITY)
    fd = os.open(raw_path(key), os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(fd, "wb") as temporary_raw:
        temporary_raw.write(data)
    return f"{day}/{stem}.jpg", f"{day}/{stem}_t.jpg"


def photo_path(key: str) -> Path:
    """根据照片键返回展示图路径。"""
    return DATA_DIR / "photos" / Path(key)


def media_url(key: str) -> str:
    """返回需要登录后访问的媒体 URL。"""
    return "/api/media/" + key.lstrip("/")


def raw_path(key: str) -> Path:
    return Path(gettempdir()) / ("dietcal-upload-" + Path(key).stem)


def encode_vlm(data: bytes, destination: Path, size: int, quality: int) -> None:
    with Image.open(BytesIO(data)) as source:
        image = ImageOps.exif_transpose(source)
        profile = image.info.get("icc_profile")
        if profile:
            try:
                image = ImageCms.profileToProfile(image, ImageCms.ImageCmsProfile(BytesIO(profile)), ImageCms.createProfile("sRGB"), outputMode="RGB")
            except (OSError, ValueError, ImageCms.PyCMSError):
                image = image.convert("RGB")
        else:
            image = image.convert("RGB")
        image.thumbnail((size, size), Image.Resampling.LANCZOS)
        image.save(destination, format="JPEG", quality=quality, subsampling=0, optimize=True, progressive=False, exif=b"")


def vlm_path(key: str) -> Path:
    display = photo_path(key)
    target = display.with_name(display.stem + "_vlm.jpg")
    if not target.exists():
        source = raw_path(key)
        if not source.exists():
            source = photo_path(view_key(key))
            if source == display:
                raise StorageError("缺少原始上传和归档图，无法生成识别图")
        encode_vlm(source.read_bytes(), target, VLM_SIZE, VLM_QUALITY)
    return target


def view_key(key: str) -> str:
    display = photo_path(key)
    for ext in (".jpg", ".jpeg", ".png", ".webp", ".heic"):
        candidate = display.with_name(display.stem + "_orig" + ext)
        if candidate.exists():
            return str(Path(key).with_name(candidate.name))
    return key
