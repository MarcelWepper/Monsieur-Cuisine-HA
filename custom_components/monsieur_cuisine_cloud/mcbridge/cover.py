"""Validate a reviewed JPEG pair, generate a default cover, and verify the saved private recipe."""
from __future__ import annotations

import base64
import binascii
from functools import lru_cache
import io
import os
import struct

DETAILS_SIZE = (1560, 945)
THUMBNAIL_SIZE = (780, 473)
DEFAULT_COVER_RGB = (34, 56, 67)
_DEFAULT_TITLE = "Monsieur Cuisine"
# Bundled first: the Home Assistant container ships none of the system fonts below, and Pillow's
# built-in fallback has no umlauts or ß (they printed as boxes on the Smart).
_BUNDLED_FONT = os.path.join(os.path.dirname(__file__), "fonts", "NotoSans-Bold-subset.ttf")
_FONT_CANDIDATES = (
    _BUNDLED_FONT,
    "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
    "/usr/share/fonts/ttf-dejavu/DejaVuSans-Bold.ttf",
    "/usr/share/fonts/dejavu/DejaVuSans-Bold.ttf",
    "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf",
    "/usr/share/fonts/liberation/LiberationSans-Bold.ttf",
    "/System/Library/Fonts/Helvetica.ttc",
    "/Library/Fonts/Arial.ttf",
)

# Standard ITU-T T.81 Annex K quantization tables (natural 8x8 order) and zig-zag scan order.
_ZIGZAG = (
    0, 1, 8, 16, 9, 2, 3, 10,
    17, 24, 32, 25, 18, 11, 4, 5,
    12, 19, 26, 33, 40, 48, 41, 34,
    27, 20, 13, 6, 7, 14, 21, 28,
    35, 42, 49, 56, 57, 50, 43, 36,
    29, 22, 15, 23, 30, 37, 44, 51,
    58, 59, 52, 45, 38, 31, 39, 46,
    53, 60, 61, 54, 47, 55, 62, 63,
)
_LUM_QUANT = (
    16, 11, 10, 16, 24, 40, 51, 61,
    12, 12, 14, 19, 26, 58, 60, 55,
    14, 13, 16, 24, 40, 57, 69, 56,
    14, 17, 22, 29, 51, 87, 80, 62,
    18, 22, 37, 56, 68, 109, 103, 77,
    24, 35, 55, 64, 81, 104, 113, 92,
    49, 64, 78, 87, 103, 121, 120, 101,
    72, 92, 95, 98, 112, 100, 103, 99,
)
_CHR_QUANT = (
    17, 18, 24, 47, 99, 99, 99, 99,
    18, 21, 26, 66, 99, 99, 99, 99,
    24, 26, 56, 99, 99, 99, 99, 99,
    47, 66, 99, 99, 99, 99, 99, 99,
    99, 99, 99, 99, 99, 99, 99, 99,
    99, 99, 99, 99, 99, 99, 99, 99,
    99, 99, 99, 99, 99, 99, 99, 99,
    99, 99, 99, 99, 99, 99, 99, 99,
)

# Standard ITU-T T.81 Annex K.3-K.6 Huffman tables.
_LUM_DC_BITS = (0, 1, 5, 1, 1, 1, 1, 1, 1, 0, 0, 0, 0, 0, 0, 0)
_LUM_DC_VALS = tuple(range(12))
_CHR_DC_BITS = (0, 3, 1, 1, 1, 1, 1, 1, 1, 1, 1, 0, 0, 0, 0, 0)
_CHR_DC_VALS = tuple(range(12))
_LUM_AC_BITS = (0, 2, 1, 3, 3, 2, 4, 3, 5, 5, 4, 4, 0, 0, 1, 125)
_LUM_AC_VALS = (
    0x01, 0x02, 0x03, 0x00, 0x04, 0x11, 0x05, 0x12,
    0x21, 0x31, 0x41, 0x06, 0x13, 0x51, 0x61, 0x07,
    0x22, 0x71, 0x14, 0x32, 0x81, 0x91, 0xA1, 0x08,
    0x23, 0x42, 0xB1, 0xC1, 0x15, 0x52, 0xD1, 0xF0,
    0x24, 0x33, 0x62, 0x72, 0x82, 0x09, 0x0A, 0x16,
    0x17, 0x18, 0x19, 0x1A, 0x25, 0x26, 0x27, 0x28,
    0x29, 0x2A, 0x34, 0x35, 0x36, 0x37, 0x38, 0x39,
    0x3A, 0x43, 0x44, 0x45, 0x46, 0x47, 0x48, 0x49,
    0x4A, 0x53, 0x54, 0x55, 0x56, 0x57, 0x58, 0x59,
    0x5A, 0x63, 0x64, 0x65, 0x66, 0x67, 0x68, 0x69,
    0x6A, 0x73, 0x74, 0x75, 0x76, 0x77, 0x78, 0x79,
    0x7A, 0x83, 0x84, 0x85, 0x86, 0x87, 0x88, 0x89,
    0x8A, 0x92, 0x93, 0x94, 0x95, 0x96, 0x97, 0x98,
    0x99, 0x9A, 0xA2, 0xA3, 0xA4, 0xA5, 0xA6, 0xA7,
    0xA8, 0xA9, 0xAA, 0xB2, 0xB3, 0xB4, 0xB5, 0xB6,
    0xB7, 0xB8, 0xB9, 0xBA, 0xC2, 0xC3, 0xC4, 0xC5,
    0xC6, 0xC7, 0xC8, 0xC9, 0xCA, 0xD2, 0xD3, 0xD4,
    0xD5, 0xD6, 0xD7, 0xD8, 0xD9, 0xDA, 0xE1, 0xE2,
    0xE3, 0xE4, 0xE5, 0xE6, 0xE7, 0xE8, 0xE9, 0xEA,
    0xF1, 0xF2, 0xF3, 0xF4, 0xF5, 0xF6, 0xF7, 0xF8,
    0xF9, 0xFA,
)
_CHR_AC_BITS = (0, 2, 1, 2, 4, 4, 3, 4, 7, 5, 4, 4, 0, 1, 2, 119)
_CHR_AC_VALS = (
    0x00, 0x01, 0x02, 0x03, 0x11, 0x04, 0x05, 0x21,
    0x31, 0x06, 0x12, 0x41, 0x51, 0x07, 0x61, 0x71,
    0x13, 0x22, 0x32, 0x81, 0x08, 0x14, 0x42, 0x91,
    0xA1, 0xB1, 0xC1, 0x09, 0x23, 0x33, 0x52, 0xF0,
    0x15, 0x62, 0x72, 0xD1, 0x0A, 0x16, 0x24, 0x34,
    0xE1, 0x25, 0xF1, 0x17, 0x18, 0x19, 0x1A, 0x26,
    0x27, 0x28, 0x29, 0x2A, 0x35, 0x36, 0x37, 0x38,
    0x39, 0x3A, 0x43, 0x44, 0x45, 0x46, 0x47, 0x48,
    0x49, 0x4A, 0x53, 0x54, 0x55, 0x56, 0x57, 0x58,
    0x59, 0x5A, 0x63, 0x64, 0x65, 0x66, 0x67, 0x68,
    0x69, 0x6A, 0x73, 0x74, 0x75, 0x76, 0x77, 0x78,
    0x79, 0x7A, 0x82, 0x83, 0x84, 0x85, 0x86, 0x87,
    0x88, 0x89, 0x8A, 0x92, 0x93, 0x94, 0x95, 0x96,
    0x97, 0x98, 0x99, 0x9A, 0xA2, 0xA3, 0xA4, 0xA5,
    0xA6, 0xA7, 0xA8, 0xA9, 0xAA, 0xB2, 0xB3, 0xB4,
    0xB5, 0xB6, 0xB7, 0xB8, 0xB9, 0xBA, 0xC2, 0xC3,
    0xC4, 0xC5, 0xC6, 0xC7, 0xC8, 0xC9, 0xCA, 0xD2,
    0xD3, 0xD4, 0xD5, 0xD6, 0xD7, 0xD8, 0xD9, 0xDA,
    0xE2, 0xE3, 0xE4, 0xE5, 0xE6, 0xE7, 0xE8, 0xE9,
    0xEA, 0xF2, 0xF3, 0xF4, 0xF5, 0xF6, 0xF7, 0xF8,
    0xF9, 0xFA,
)


def _huffman_codes(bits: tuple[int, ...], vals: tuple[int, ...]) -> dict[int, tuple[int, int]]:
    """Build canonical Huffman (code, bit_length) table from DHT counts and symbols."""
    codes: dict[int, tuple[int, int]] = {}
    code = 0
    idx = 0
    for length, count in enumerate(bits, start=1):
        for _ in range(count):
            codes[vals[idx]] = (code, length)
            code += 1
            idx += 1
        code <<= 1
    return codes


_LUM_DC_CODES = _huffman_codes(_LUM_DC_BITS, _LUM_DC_VALS)
_CHR_DC_CODES = _huffman_codes(_CHR_DC_BITS, _CHR_DC_VALS)
_LUM_AC_EOB = _huffman_codes(_LUM_AC_BITS, _LUM_AC_VALS)[0x00]
_CHR_AC_EOB = _huffman_codes(_CHR_AC_BITS, _CHR_AC_VALS)[0x00]


def _segment(marker: int, payload: bytes) -> bytes:
    return bytes((0xFF, marker)) + struct.pack(">H", len(payload) + 2) + payload


def _encode_dc(diff: int, dc_codes: dict[int, tuple[int, int]]) -> tuple[tuple[int, int], ...]:
    if diff == 0:
        return (dc_codes[0],)
    magnitude = abs(diff)
    size = magnitude.bit_length()
    bits = diff if diff > 0 else diff + (1 << size) - 1
    return (dc_codes[size], (bits, size))


def solid_jpeg(width: int, height: int, rgb: tuple[int, int, int] = DEFAULT_COVER_RGB) -> bytes:
    """Create a valid baseline 4:2:0 JFIF JPEG filled with one solid RGB colour."""
    if not (1 <= width <= 65535 and 1 <= height <= 65535):
        raise ValueError("Invalid JPEG dimensions")
    if len(rgb) != 3 or any(not 0 <= channel <= 255 for channel in rgb):
        raise ValueError("Invalid RGB colour")
    r, g, b = rgb
    y = 0.299 * r + 0.587 * g + 0.114 * b
    cb = -0.168736 * r - 0.331264 * g + 0.5 * b + 128.0
    cr = 0.5 * r - 0.418688 * g - 0.081312 * b + 128.0
    dc_y = round(8.0 * (y - 128.0) / _LUM_QUANT[0])
    dc_cb = round(8.0 * (cb - 128.0) / _CHR_QUANT[0])
    dc_cr = round(8.0 * (cr - 128.0) / _CHR_QUANT[0])

    # Entropy-coded scan: MCU 0 sets the DC levels; every remaining 16x16 MCU has zero DC diff.
    buf = 0
    nbits = 0
    scan = bytearray()

    def write_bits(value: int, length: int) -> None:
        nonlocal buf, nbits
        buf = (buf << length) | value
        nbits += length
        while nbits >= 8:
            nbits -= 8
            byte = (buf >> nbits) & 0xFF
            scan.append(byte)
            if byte == 0xFF:
                scan.append(0x00)
        buf &= (1 << nbits) - 1

    # MCU 0: 4 Y blocks, 1 Cb block, 1 Cr block.
    for pair in (*_encode_dc(dc_y, _LUM_DC_CODES), _LUM_AC_EOB):
        write_bits(*pair)
    for _ in range(3):
        write_bits(*_LUM_DC_CODES[0])
        write_bits(*_LUM_AC_EOB)
    for pair in (*_encode_dc(dc_cb, _CHR_DC_CODES), _CHR_AC_EOB):
        write_bits(*pair)
    for pair in (*_encode_dc(dc_cr, _CHR_DC_CODES), _CHR_AC_EOB):
        write_bits(*pair)

    # All remaining MCUs emit 4x(Y DC=0 + EOB), Cb DC=0 + EOB, Cr DC=0 + EOB.
    zero_mcu_bits = 0
    zero_mcu_len = 0
    for code, length in (
        *(_LUM_DC_CODES[0], _LUM_AC_EOB) * 4,
        _CHR_DC_CODES[0], _CHR_AC_EOB,
        _CHR_DC_CODES[0], _CHR_AC_EOB,
    ):
        zero_mcu_bits = (zero_mcu_bits << length) | code
        zero_mcu_len += length

    total_mcus = ((width + 15) // 16) * ((height + 15) // 16)
    for _ in range(total_mcus - 1):
        write_bits(zero_mcu_bits, zero_mcu_len)

    if nbits:
        # Pad the final incomplete byte with 1-bits per ITU-T T.81 section F.1.2.3.
        write_bits((1 << (8 - nbits)) - 1, 8 - nbits)

    app0 = _segment(0xE0, b"JFIF\x00\x01\x01\x00\x00\x01\x00\x01\x00\x00")
    dqt_y = _segment(0xDB, bytes((0x00, *(_LUM_QUANT[i] for i in _ZIGZAG))))
    dqt_c = _segment(0xDB, bytes((0x01, *(_CHR_QUANT[i] for i in _ZIGZAG))))
    sof0 = _segment(0xC0, struct.pack(">BHHB", 8, height, width, 3) + bytes((
        1, 0x22, 0,
        2, 0x11, 1,
        3, 0x11, 1,
    )))
    dht = b"".join(
        _segment(0xC4, bytes((table_id, *bits, *vals)))
        for table_id, bits, vals in (
            (0x00, _LUM_DC_BITS, _LUM_DC_VALS),
            (0x10, _LUM_AC_BITS, _LUM_AC_VALS),
            (0x01, _CHR_DC_BITS, _CHR_DC_VALS),
            (0x11, _CHR_AC_BITS, _CHR_AC_VALS),
        )
    )
    sos = _segment(0xDA, bytes((3, 1, 0x00, 2, 0x11, 3, 0x11, 0x00, 0x3F, 0x00)))
    return b"\xff\xd8" + app0 + dqt_y + dqt_c + sof0 + dht + sos + bytes(scan) + b"\xff\xd9"


def _load_font(size: int):
    from PIL import ImageFont

    for path in _FONT_CANDIDATES:
        try:
            return ImageFont.truetype(path, size=size)
        except OSError:
            continue
    try:
        return ImageFont.load_default(size=size)
    except TypeError:
        return ImageFont.load_default()


def _wrap_title(draw, text: str, font, max_width: int, max_lines: int = 3) -> list[str]:
    words = text.split()
    if not words:
        return [_DEFAULT_TITLE]
    lines: list[str] = []
    current = words[0]
    for word in words[1:]:
        candidate = f"{current} {word}"
        if draw.textlength(candidate, font=font) <= max_width:
            current = candidate
        else:
            lines.append(current)
            current = word
    lines.append(current)
    if len(lines) <= max_lines:
        return lines
    kept = lines[:max_lines]
    last = kept[-1]
    while len(last) > 1 and draw.textlength(f"{last}…", font=font) > max_width:
        last = last[:-1].rstrip()
    kept[-1] = f"{last}…"
    return kept


def _titled_jpeg(width: int, height: int, title: str, rgb: tuple[int, int, int] = DEFAULT_COVER_RGB) -> bytes | None:
    """Render a JPEG cover with a dark background and centred white title text using Pillow."""
    try:
        from PIL import Image, ImageDraw
    except ImportError:
        return None

    clean_title = " ".join((title or "").split()) or _DEFAULT_TITLE
    img = Image.new("RGB", (width, height), rgb)
    draw = ImageDraw.Draw(img)

    # Subtle inset frame to give the card structure on the Smart display.
    margin = max(12, round(min(width, height) * 0.05))
    frame_rgb = tuple(min(255, c + 36) for c in rgb)
    draw.rectangle(
        (margin, margin, width - margin, height - margin),
        outline=frame_rgb,
        width=max(2, round(min(width, height) * 0.005)),
    )

    max_text_width = round(width * 0.80)
    base_size = max(24, round(height * 0.115))
    font = _load_font(base_size)
    lines = _wrap_title(draw, clean_title, font, max_text_width, max_lines=3)
    # Shrink slightly if any single long word still overflows.
    while base_size > 20 and any(draw.textlength(line, font=font) > max_text_width for line in lines):
        base_size = round(base_size * 0.85)
        font = _load_font(base_size)
        lines = _wrap_title(draw, clean_title, font, max_text_width, max_lines=3)

    # A fixed line height: measuring each line's own glyphs spaced the lines unevenly.
    step = round(base_size * 1.34)
    y = (height - step * len(lines)) / 2
    for line in lines:
        lw = draw.textlength(line, font=font)
        draw.text(((width - lw) / 2, y), line, fill=(255, 255, 255), font=font)
        y += step

    out = io.BytesIO()
    img.save(out, format="JPEG", quality=88, subsampling=2)
    return out.getvalue()


@lru_cache(maxsize=1)
def _cached_default_cover() -> tuple[bytes, bytes]:
    return (solid_jpeg(*DETAILS_SIZE), solid_jpeg(*THUMBNAIL_SIZE))


def default_cover(title: str | None = None) -> dict[str, bytes]:
    """Return a JPEG cover pair sized for a private Monsieur Cuisine recipe."""
    details = _titled_jpeg(*DETAILS_SIZE, title or _DEFAULT_TITLE)
    thumbnail = _titled_jpeg(*THUMBNAIL_SIZE, title or _DEFAULT_TITLE)
    if details is not None and thumbnail is not None:
        return {"details": details, "thumbnail": thumbnail}
    fallback_details, fallback_thumbnail = _cached_default_cover()
    return {"details": fallback_details, "thumbnail": fallback_thumbnail}


def jpeg_bytes(value):
    if not isinstance(value, str) or len(value) > 2800000:
        raise ValueError("Invalid cover size")
    try:
        image = base64.b64decode(value, validate=True)
    except binascii.Error as err:
        raise ValueError("Invalid cover encoding") from err
    if not image.startswith(b"\xff\xd8\xff") or not image.endswith(b"\xff\xd9"):
        raise ValueError("Expected a JPEG cover")
    return image


def saved_as_reviewed(saved, payload):
    if saved.get("status") != "private-publish" or saved.get("title") != payload["title"]:
        return False
    for field in ("thumbnail", "detailsImage"):
        media = saved.get(field) or {}
        if str((media.get("landscapeMedia") or {}).get("id") or media.get("landscapeMediaId")) != str(payload[field]["landscapeMediaId"]):
            return False
    def contents(recipe):
        size = recipe["servingSizes"][0]
        ingredients = [(i.get("name"), str(i.get("amount") or ""), i.get("unit") or "")
                       for group in size["ingredientGroups"] for i in group["ingredients"]]
        steps = []
        for s in size["steps"]:
            mode = s.get("mode") or {}
            settings = [{k: d.get(k) for k in ("weight", "temperature", "speed", "time", "clockwise")}
                        for d in mode.get("deviceSettings") or []]
            steps.append((s.get("title"), s.get("description") or "", mode.get("type"), settings))
        return str(size["amount"]), ingredients, steps
    try:
        return contents(saved) == contents(payload)
    except (KeyError, IndexError, TypeError):
        return False
