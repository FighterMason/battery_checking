"""图像处理（需求 IMG-03/IMG-04）：解码校验、尺寸读取、缩略图。不覆盖原图。"""
import io

from PIL import Image, UnidentifiedImageError

from app.core import errors

THUMBNAIL_MAX_EDGE = 320
PDF_IMAGE_MAX_EDGE = 1200


def decode_image(data: bytes, allowed_formats: list[str]) -> tuple[int, int, str]:
    """实际解码校验（不信任文件名/声明的 MIME，需求 §16.1-4）。

    返回 (width, height, pil_format)；失败抛 IMAGE_FILE_CORRUPTED / UNSUPPORTED_IMAGE_TYPE。
    """
    try:
        with Image.open(io.BytesIO(data)) as img:
            img.verify()
        with Image.open(io.BytesIO(data)) as img:
            fmt = (img.format or "").upper()
            width, height = img.size
    except (UnidentifiedImageError, OSError):
        raise errors.image_file_corrupted()
    if fmt not in allowed_formats:
        raise errors.unsupported_image_type()
    return width, height, fmt


def make_thumbnail(data: bytes, fmt: str) -> bytes:
    with Image.open(io.BytesIO(data)) as img:
        img = img.convert("RGB")
        img.thumbnail((THUMBNAIL_MAX_EDGE, THUMBNAIL_MAX_EDGE))
        buf = io.BytesIO()
        img.save(buf, format="JPEG", quality=80)
        return buf.getvalue()


def downscale_for_pdf(data: bytes, max_edge: int = PDF_IMAGE_MAX_EDGE) -> bytes:
    """PDF 排版用压缩图；归档原图保持原分辨率（需求 §9.3-5）。"""
    with Image.open(io.BytesIO(data)) as img:
        img = img.convert("RGB")
        img.thumbnail((max_edge, max_edge))
        buf = io.BytesIO()
        img.save(buf, format="JPEG", quality=75)
        return buf.getvalue()


MIME_BY_FORMAT = {"JPEG": "image/jpeg", "PNG": "image/png"}
