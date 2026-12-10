"""Tests for the default JPEG cover generator and cover validation."""
import base64
import struct
import sys
from pathlib import Path

import pytest

sys.path.append(str(Path(__file__).resolve().parents[1] / "custom_components" / "monsieur_cuisine_cloud" / "mcbridge"))

from cover import (  # noqa: E402
    DETAILS_SIZE,
    THUMBNAIL_SIZE,
    default_cover,
    jpeg_bytes,
    saved_as_reviewed,
    solid_jpeg,
)


def _parse_jpeg(data: bytes) -> tuple[int, int, bool]:
    """Walk JPEG markers to extract SOF0 (width, height) and verify scan byte-stuffing."""
    assert data.startswith(b"\xff\xd8")
    assert data.endswith(b"\xff\xd9")
    pos = 2
    dims = None
    has_jfif = False
    while pos < len(data) - 2:
        assert data[pos] == 0xFF, f"Expected marker at {pos}"
        marker = data[pos + 1]
        pos += 2
        length = struct.unpack(">H", data[pos:pos + 2])[0]
        body = data[pos + 2:pos + length]
        pos += length
        if marker == 0xE0 and body.startswith(b"JFIF\x00"):
            has_jfif = True
        elif marker == 0xC0:
            precision, height, width, components = struct.unpack(">BHHB", body[:6])
            assert precision == 8
            assert components == 3
            dims = (width, height)
        elif marker == 0xDA:
            # Entropy-coded data runs until EOI; every 0xFF inside must be stuffed with 0x00.
            scan = data[pos:-2]
            i = 0
            while i < len(scan):
                if scan[i] == 0xFF:
                    assert i + 1 < len(scan) and scan[i + 1] == 0x00, f"Unstuffed 0xFF in scan at {i}"
                    i += 2
                else:
                    i += 1
            break
    assert dims is not None
    return dims[0], dims[1], has_jfif


def test_default_cover_sizes_and_validity():
    cover = default_cover()
    assert set(cover) == {"details", "thumbnail"}
    assert _parse_jpeg(cover["details"]) == (*DETAILS_SIZE, True)
    assert _parse_jpeg(cover["thumbnail"]) == (*THUMBNAIL_SIZE, True)
    for image in cover.values():
        encoded = base64.b64encode(image).decode("ascii")
        assert jpeg_bytes(encoded) == image

    # Mutating the returned dict must not affect subsequent calls.
    cover["details"] = b""
    assert _parse_jpeg(default_cover()["details"]) == (*DETAILS_SIZE, True)

    titled = default_cover("Cremige Tomatensuppe mit Basilikum")
    assert set(titled) == {"details", "thumbnail"}
    assert _parse_jpeg(titled["details"]) == (*DETAILS_SIZE, True)
    assert _parse_jpeg(titled["thumbnail"]) == (*THUMBNAIL_SIZE, True)


@pytest.mark.parametrize("size", [(1, 1), (16, 16), (33, 17), (780, 473), (1560, 945)])
@pytest.mark.parametrize("rgb", [(0, 0, 0), (255, 255, 255), (255, 0, 0), (0, 255, 0), (0, 0, 255), (242, 238, 232)])
def test_solid_jpeg_various_sizes_and_colours(size, rgb):
    data = solid_jpeg(*size, rgb)
    assert _parse_jpeg(data) == (*size, True)


def test_solid_jpeg_rejects_invalid_inputs():
    for bad_size in [(0, 10), (10, 0), (-1, 10), (65536, 10)]:
        with pytest.raises(ValueError):
            solid_jpeg(*bad_size)
    for bad_rgb in [(-1, 0, 0), (0, 256, 0), (0, 0)]:
        with pytest.raises(ValueError):
            solid_jpeg(16, 16, bad_rgb)  # type: ignore[arg-type]


def test_jpeg_bytes_validation():
    sample = base64.b64encode(b"\xff\xd8\xff\xe0\xff\xd9").decode("ascii")
    assert jpeg_bytes(sample) == b"\xff\xd8\xff\xe0\xff\xd9"
    with pytest.raises(ValueError):
        jpeg_bytes(123)
    with pytest.raises(ValueError):
        jpeg_bytes("not-base64!")
    with pytest.raises(ValueError):
        jpeg_bytes(base64.b64encode(b"PNGDATA").decode("ascii"))


def test_saved_as_reviewed_checks_media_and_contents():
    payload = {
        "status": "private-publish",
        "title": "Peas",
        "detailsImage": {"landscapeMediaId": 10},
        "thumbnail": {"landscapeMediaId": 11},
        "servingSizes": [{
            "amount": 4,
            "ingredientGroups": [{"ingredients": [{"name": "peas", "amount": "100", "unit": "g"}]}],
            "steps": [{"title": "Add peas", "description": "Add peas."}],
        }],
    }
    saved = {
        **payload,
        "detailsImage": {"landscapeMedia": {"id": 10}},
        "thumbnail": {"landscapeMedia": {"id": 11}},
    }
    assert saved_as_reviewed(saved, payload)
    assert not saved_as_reviewed({**saved, "status": "draft"}, payload)
    assert not saved_as_reviewed({**saved, "thumbnail": {"landscapeMedia": {"id": 99}}}, payload)


def test_cover_font_draws_umlauts():
    pytest = __import__("pytest")
    pytest.importorskip("PIL")
    from PIL import ImageFont

    from mcbridge import cover as module

    font = module._load_font(60)
    assert font.path == module._BUNDLED_FONT
    # A missing glyph draws the same box for every character.
    missing = bytes(font.getmask("\uffff"))
    for char in "äöüÄÖÜßéșț":
        assert bytes(font.getmask(char)) != missing, char
    assert isinstance(font, ImageFont.FreeTypeFont)
