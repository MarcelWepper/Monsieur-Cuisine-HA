"""Read a public recipe page for the import, never an address inside the home network.

The check runs twice: before each request (for a clear error) and in the connection's
own name resolution, so a name cannot resolve to a public address first and to a
local one when the connection is made.
"""
from __future__ import annotations

from typing import Any

import ipaddress
import socket

import aiohttp
from aiohttp.abc import AbstractResolver, ResolveResult
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError
from yarl import URL

from .const import DOMAIN

MAX_RECIPE_PAGE = 4 * 1024 * 1024
MAX_REDIRECTS = 3
_NAT64 = ipaddress.ip_network("64:ff9b::/96")
_SITE_LOCAL = ipaddress.ip_network("fec0::/10")


def address_allowed(host: str) -> bool:
    """True for a public unicast address; IPv4-mapped IPv6 is judged by its IPv4 part."""
    try:
        address = ipaddress.ip_address(host.split("%")[0])
    except ValueError:
        return False
    if isinstance(address, ipaddress.IPv6Address):
        if address.ipv4_mapped:
            address = address.ipv4_mapped
        elif address in _NAT64 or address in _SITE_LOCAL:
            return False
    return address.is_global and not address.is_multicast


def _refused(key: str) -> HomeAssistantError:
    return HomeAssistantError(translation_domain=DOMAIN, translation_key=key)


class PublicResolver(AbstractResolver):
    """Name resolution for the recipe request that returns public addresses only."""

    def __init__(self) -> None:
        self._inner = aiohttp.ThreadedResolver()

    async def resolve(self, host: str, port: int = 0, family: socket.AddressFamily = socket.AF_INET) -> list[ResolveResult]:
        found = [info for info in await self._inner.resolve(host, port, family) if address_allowed(info["host"])]
        if not found:
            raise OSError(f"{host} has no public address")
        return found

    async def close(self) -> None:
        await self._inner.close()


async def check_public(
    hass: HomeAssistant, url: str, *,
    unavailable: str = "recipe_page_unavailable", not_public: str = "recipe_page_not_public",
) -> None:
    try:
        parsed = URL(url)
        host, port = parsed.host, parsed.port
    except ValueError as err:
        raise _refused(unavailable) from err
    if parsed.scheme not in ("http", "https") or not host:
        raise _refused(unavailable)
    try:
        infos = await hass.loop.getaddrinfo(host, port, type=socket.SOCK_STREAM)
    except (OSError, UnicodeError) as err:
        raise _refused(unavailable) from err
    if not infos or not all(address_allowed(str(info[4][0])) for info in infos):
        raise _refused(not_public)


async def fetch_public_bytes(
    hass: HomeAssistant, url: str, *, limit: int,
    unavailable: str = "recipe_page_unavailable", not_public: str = "recipe_page_not_public",
    too_large: str = "recipe_page_too_large",
) -> tuple[bytes, str | None]:
    """Read a public address, at most ``limit`` bytes, following up to three checked redirects.

    Shared by the recipe import and the cover download (H012): no loopback, private or
    link-local target, also not through a redirect or a name that resolves to one.
    """
    connector = aiohttp.TCPConnector(resolver=PublicResolver())
    try:
        async with aiohttp.ClientSession(connector=connector) as session:
            for _ in range(MAX_REDIRECTS + 1):
                await check_public(hass, url, unavailable=unavailable, not_public=not_public)
                async with session.get(url, allow_redirects=False, timeout=aiohttp.ClientTimeout(total=20),
                                       headers={"user-agent": "Mozilla/5.0 (Home Assistant)"}) as resp:
                    if resp.status in (301, 302, 303, 307, 308) and resp.headers.get("Location"):
                        url = str(resp.url.join(URL(resp.headers["Location"])))
                        continue
                    resp.raise_for_status()
                    body = bytearray()
                    async for chunk in resp.content.iter_chunked(65536):
                        if len(body) + len(chunk) > limit:
                            raise _refused(too_large)
                        body.extend(chunk)
                    return bytes(body), resp.charset
    except (TimeoutError, aiohttp.ClientError, LookupError, ValueError, UnicodeError) as err:
        raise _refused(unavailable) from err
    raise _refused(unavailable)


async def fetch_recipe_page(hass: HomeAssistant, url: str) -> str:
    """Read a public recipe page, at most 4 MB, following up to three checked redirects."""
    body, charset = await fetch_public_bytes(hass, url, limit=MAX_RECIPE_PAGE)
    try:
        return body.decode(charset or "utf-8", errors="replace")
    except (LookupError, UnicodeError) as err:
        raise _refused("recipe_page_unavailable") from err
