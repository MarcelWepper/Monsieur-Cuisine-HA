"""Resize and encode cover photos for private Monsieur Cuisine recipes."""
from __future__ import annotations

import base64
import io

from PIL import Image, ImageOps, UnidentifiedImageError

from .mcbridge.cover import DETAILS_SIZE, THUMBNAIL_SIZE

MAX_BASE64_LENGTH = 2_800_000
_QUALITIES = (88, 82, 76, 70, 65, 60)


def _crop_and_resize(image: Image.Image, target: tuple[int, int]) -> Image.Image:
    """Centre-crop to the target aspect ratio and resize with LANCZOS."""
    tw, th = target
    iw, ih = image.size
    if iw < 1 or ih < 1:
        raise ValueError("Image has zero size")
    target_ratio = tw / th
    image_ratio = iw / ih
    if image_ratio > target_ratio:
        new_w = max(1, round(ih * target_ratio))
        left = (iw - new_w) // 2
        cropped = image.crop((left, 0, left + new_w, ih))
    elif image_ratio < target_ratio:
        new_h = max(1, round(iw / target_ratio))
        top = (ih - new_h) // 2
        cropped = image.crop((0, top, iw, top + new_h))
    else:
        cropped = image
    return cropped.resize((tw, th), Image.Resampling.LANCZOS)


def _encode_jpeg_b64(image: Image.Image) -> str:
    for quality in _QUALITIES:
        buf = io.BytesIO()
        image.save(buf, format="JPEG", quality=quality, subsampling=2)
        encoded = base64.b64encode(buf.getvalue()).decode("ascii")
        if len(encoded) <= MAX_BASE64_LENGTH:
            return encoded
    raise ValueError("Encoded cover JPEG exceeds size limit")


def render_cover(data: bytes) -> dict[str, str]:
    """Decode an image and return base64 JPEGs for details (1560x945) and thumbnail (780x473)."""
    if not isinstance(data, (bytes, bytearray)) or not data:
        raise ValueError("Empty image data")
    try:
        with Image.open(io.BytesIO(data)) as opened:
            opened.load()
            transposed = ImageOps.exif_transpose(opened)
            if transposed.mode in ("RGBA", "LA") or (
                transposed.mode == "P" and "transparency" in transposed.info
            ):
                rgba = transposed.convert("RGBA")
                background = Image.new("RGB", rgba.size, (255, 255, 255))
                background.paste(rgba, mask=rgba.split()[-1])
                rgb = background
            else:
                rgb = transposed.convert("RGB")
    except (UnidentifiedImageError, OSError, ValueError) as err:
        raise ValueError("Undecodable image") from err

    details = _encode_jpeg_b64(_crop_and_resize(rgb, DETAILS_SIZE))
    thumbnail = _encode_jpeg_b64(_crop_and_resize(rgb, THUMBNAIL_SIZE))
    return {"details": details, "thumbnail": thumbnail}
