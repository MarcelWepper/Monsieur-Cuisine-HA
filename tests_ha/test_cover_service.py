"""Tests for cover_image.render_cover and monsieur_cuisine_cloud.set_recipe_cover."""
from __future__ import annotations

import base64
import io
from unittest.mock import AsyncMock, MagicMock, patch

from PIL import Image
import pytest
from homeassistant.core import Context, HomeAssistant
from homeassistant.exceptions import HomeAssistantError, Unauthorized
from homeassistant.setup import async_setup_component

from custom_components.monsieur_cuisine_cloud.const import DOMAIN
from custom_components.monsieur_cuisine_cloud.cover_image import render_cover


def _png_bytes(width: int = 800, height: int = 800) -> bytes:
    buf = io.BytesIO()
    Image.new("RGBA", (width, height), (120, 40, 200, 255)).save(buf, format="PNG")
    return buf.getvalue()


def test_render_cover_outputs_exact_jpeg_sizes() -> None:
    result = render_cover(_png_bytes(1000, 1000))
    assert set(result) == {"details", "thumbnail"}
    for key, expected in (("details", (1560, 945)), ("thumbnail", (780, 473))):
        raw = base64.b64decode(result[key])
        with Image.open(io.BytesIO(raw)) as img:
            assert img.format == "JPEG"
            assert img.size == expected

    with pytest.raises(ValueError):
        render_cover(b"not-an-image")


async def _setup(hass: HomeAssistant, config_entry) -> None:
    assert await async_setup_component(hass, "http", {})
    config_entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(config_entry.entry_id)
    await hass.async_block_till_done()


async def test_set_recipe_cover_path_url_and_permissions(
    hass: HomeAssistant, config_entry, mock_cloud, hass_read_only_user, tmp_path
) -> None:
    await _setup(hass, config_entry)
    png = _png_bytes(600, 400)

    # Non-admin user is refused.
    with pytest.raises(Unauthorized):
        await hass.services.async_call(
            DOMAIN, "set_recipe_cover",
            {"config_entry_id": config_entry.entry_id, "recipe_id": 18, "image_url": "http://192.168.1.5/p.png"},
            blocking=True, return_response=True,
            context=Context(user_id=hass_read_only_user.id),
        )

    # Path outside allowlist_external_dirs is refused.
    secret = tmp_path / "outside.png"
    secret.write_bytes(png)
    with pytest.raises(HomeAssistantError) as denied:
        await hass.services.async_call(
            DOMAIN, "set_recipe_cover",
            {"config_entry_id": config_entry.entry_id, "recipe_id": 18, "image_path": str(secret)},
            blocking=True, return_response=True,
        )
    assert denied.value.translation_key == "cover_path_not_allowed"

    # Mocked URL download calls the panel's cover action with the rendered private_cover.
    async def iter_chunked(_size: int):
        yield png

    fake_resp = MagicMock()
    fake_resp.status = 200
    fake_resp.content.iter_chunked = iter_chunked
    fake_cm = MagicMock()
    fake_cm.__aenter__ = AsyncMock(return_value=fake_resp)
    fake_cm.__aexit__ = AsyncMock(return_value=None)
    fake_session = MagicMock()
    fake_session.get = MagicMock(return_value=fake_cm)

    run_mock = AsyncMock(return_value={"status": "private-publish", "image": "https://cdn.invalid/cover.jpg"})
    with (
        patch("custom_components.monsieur_cuisine_cloud.recipe_services.async_get_clientsession",
              return_value=fake_session),
        patch("custom_components.monsieur_cuisine_cloud.recipe_services._run", run_mock),
    ):
        result = await hass.services.async_call(
            DOMAIN, "set_recipe_cover",
            {"config_entry_id": config_entry.entry_id, "recipe_id": 18,
             "image_url": "http://192.168.1.5:8000/dish.png", "ai_generated": False},
            blocking=True, return_response=True,
        )

    assert result == {"recipe_id": 18, "status": "private-publish", "image": "https://cdn.invalid/cover.jpg"}
    run_mock.assert_awaited_once()
    kwargs = run_mock.call_args.kwargs
    assert kwargs["action"] == "cover"
    assert kwargs["recipe_id"] == 18
    cover = kwargs["private_cover"]
    assert cover["ai_generated"] is False
    with Image.open(io.BytesIO(base64.b64decode(cover["details"]))) as img:
        assert img.size == (1560, 945)
    with Image.open(io.BytesIO(base64.b64decode(cover["thumbnail"]))) as img:
        assert img.size == (780, 473)
