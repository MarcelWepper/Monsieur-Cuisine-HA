"""The cover download reaches public addresses only, also through redirects (H012)."""
from __future__ import annotations

from unittest.mock import AsyncMock, patch

import aiohttp
import pytest
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError
from yarl import URL

from custom_components.monsieur_cuisine_cloud.recipe_fetch import fetch_public_bytes
from custom_components.monsieur_cuisine_cloud.recipe_services import _download_cover

FETCH = "custom_components.monsieur_cuisine_cloud.recipe_fetch"


class _Resp:
    def __init__(self, status: int, chunks: list[bytes] | None = None, location: str | None = None,
                 url: str = "https://img.example.net/start.jpg") -> None:
        self.status = status
        self.headers = {"Location": location} if location else {}
        self.url = URL(url)
        self.charset = None
        self._chunks = chunks or []
        self.content = self

    async def iter_chunked(self, _size: int):
        for chunk in self._chunks:
            yield chunk

    def raise_for_status(self) -> None:
        if self.status >= 400:
            raise aiohttp.ClientError("http")

    async def __aenter__(self):
        return self

    async def __aexit__(self, *args):
        return None


def _session(responses: list[_Resp], seen: list[str]):
    class _Sess:
        def __init__(self, *args, **kwargs) -> None:
            pass

        def get(self, url, **kwargs):
            seen.append(url)
            assert kwargs.get("allow_redirects") is False
            return responses.pop(0)

        async def __aenter__(self):
            return self

        async def __aexit__(self, *args):
            return None

    return _Sess


def _resolve(mapping: dict[str, str]):
    async def getaddrinfo(host, port, **kwargs):
        return [(2, 1, 6, "", (mapping[host], port or 443))]
    return getaddrinfo


@pytest.mark.parametrize("address", ["127.0.0.1", "10.1.2.3", "192.168.1.5", "169.254.169.254", "::1", "::ffff:10.0.0.1"])
async def test_a_cover_address_that_resolves_to_a_private_target_is_refused(hass: HomeAssistant, address: str) -> None:
    seen: list[str] = []
    with (
        patch.object(hass.loop, "getaddrinfo", _resolve({"img.example.net": address})),
        patch(f"{FETCH}.aiohttp.ClientSession", _session([_Resp(200, [b"x"])], seen)),
    ):
        with pytest.raises(HomeAssistantError) as err:
            await _download_cover(hass, "https://img.example.net/a.jpg")
    assert err.value.translation_key == "cover_download_failed"
    assert seen == []


@pytest.mark.parametrize("target", ["http://127.0.0.1/secret.jpg", "http://10.0.0.7/cam.jpg"])
async def test_a_redirect_into_the_home_network_is_refused_before_it_is_followed(
    hass: HomeAssistant, target: str
) -> None:
    seen: list[str] = []
    host = target.split("/")[2]
    with (
        patch.object(hass.loop, "getaddrinfo", _resolve({"img.example.net": "93.184.216.34", host: host})),
        patch(f"{FETCH}.aiohttp.ClientSession", _session([_Resp(302, location=target)], seen)),
    ):
        with pytest.raises(HomeAssistantError) as err:
            await _download_cover(hass, "https://img.example.net/a.jpg")
    assert err.value.translation_key == "cover_download_failed"
    assert seen == ["https://img.example.net/a.jpg"]


async def test_a_public_cover_is_downloaded_with_a_public_redirect(hass: HomeAssistant) -> None:
    seen: list[str] = []
    responses = [_Resp(302, location="https://cdn.example.net/b.jpg"), _Resp(200, [b"abc", b"def"])]
    with (
        patch.object(hass.loop, "getaddrinfo", _resolve({"img.example.net": "93.184.216.34",
                                                         "cdn.example.net": "93.184.216.35"})),
        patch(f"{FETCH}.aiohttp.ClientSession", _session(responses, seen)),
    ):
        assert await _download_cover(hass, "https://img.example.net/a.jpg") == b"abcdef"
    assert seen == ["https://img.example.net/a.jpg", "https://cdn.example.net/b.jpg"]


async def test_an_oversize_cover_and_an_endless_redirect_chain_are_refused(hass: HomeAssistant) -> None:
    seen: list[str] = []
    with (
        patch.object(hass.loop, "getaddrinfo", _resolve({"img.example.net": "93.184.216.34"})),
        patch(f"{FETCH}.aiohttp.ClientSession", _session([_Resp(200, [b"x" * 11])], seen)),
        patch("custom_components.monsieur_cuisine_cloud.recipe_services.MAX_COVER_DOWNLOAD_BYTES", 10),
    ):
        with pytest.raises(HomeAssistantError) as err:
            await _download_cover(hass, "https://img.example.net/big.jpg")
    assert err.value.translation_key == "cover_download_failed"
    loop = [_Resp(302, location="https://img.example.net/b.jpg") for _ in range(6)]
    with (
        patch.object(hass.loop, "getaddrinfo", _resolve({"img.example.net": "93.184.216.34"})),
        patch(f"{FETCH}.aiohttp.ClientSession", _session(loop, [])),
    ):
        with pytest.raises(HomeAssistantError) as err:
            await _download_cover(hass, "https://img.example.net/a.jpg")
    assert err.value.translation_key == "cover_download_failed"


async def test_a_failed_or_missing_cover_is_reported_as_a_download_failure(hass: HomeAssistant) -> None:
    with pytest.raises(HomeAssistantError) as err:
        await _download_cover(hass, "ftp://img.example.net/a.jpg")
    assert err.value.translation_key == "cover_download_failed"
    with (
        patch.object(hass.loop, "getaddrinfo", _resolve({"img.example.net": "93.184.216.34"})),
        patch(f"{FETCH}.aiohttp.ClientSession", _session([_Resp(404)], [])),
    ):
        with pytest.raises(HomeAssistantError) as err:
            await _download_cover(hass, "https://img.example.net/a.jpg")
    assert err.value.translation_key == "cover_download_failed"


async def test_the_recipe_import_keeps_its_own_error_keys(hass: HomeAssistant) -> None:
    with (
        patch.object(hass.loop, "getaddrinfo", _resolve({"intranet": "10.0.0.5"})),
        pytest.raises(HomeAssistantError) as err,
    ):
        await fetch_public_bytes(hass, "https://intranet/recipe", limit=10)
    assert err.value.translation_key == "recipe_page_not_public"


async def test_the_public_resolver_drops_private_answers() -> None:
    from custom_components.monsieur_cuisine_cloud.recipe_fetch import PublicResolver

    resolver = PublicResolver()
    answers = [{"host": "10.0.0.5"}, {"host": "93.184.216.34"}]
    with patch.object(resolver._inner, "resolve", AsyncMock(return_value=answers)):
        assert await resolver.resolve("img.example.net") == [{"host": "93.184.216.34"}]
    with patch.object(resolver._inner, "resolve", AsyncMock(return_value=[{"host": "127.0.0.1"}])):
        with pytest.raises(OSError):
            await resolver.resolve("img.example.net")
    await resolver.close()
