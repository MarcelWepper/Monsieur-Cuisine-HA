"""Stateless service for pairing and opening recipes on a Smart (H024, stage 2 without Home Assistant).

Each request carries the Tecpal JWT and, where needed, the Smart's command token.
Nothing is stored: no database, no file, no cache. Tokens go into the request to Lidl and back
to the caller only when they were refreshed. They are never written to logs, nor to error text.

The service imports ``mcbridge`` straight from the integration folder (no copy). That folder's
``__init__.py`` imports Home Assistant, but ``mcbridge`` itself does not, and importing
``mcbridge`` does not run that ``__init__.py``. The folder is appended to ``sys.path`` (not
prepended), so the stdlib ``http`` package still wins over the integration's ``http.py``.

Access: every request except ``/healthz`` needs ``Authorization: Bearer <MC_SERVICE_TOKEN>``.
Without that environment variable the service refuses to start.
"""
from __future__ import annotations

import asyncio
import hmac
import logging
import os
import sys
from collections.abc import Awaitable, Callable
from pathlib import Path
from typing import Any

import aiohttp
from aiohttp import web

_COMPONENT = Path(__file__).resolve().parent.parent / "custom_components" / "monsieur_cuisine_cloud"
if str(_COMPONENT) not in sys.path:
    sys.path.append(str(_COMPONENT))

from mcbridge.auth import McAuthError, login_with_code, new_companion_app_id  # noqa: E402
from mcbridge.client import JwtAuth, McApiError, McClient  # noqa: E402
from mcbridge.smart import read_pairing_qr  # noqa: E402

log = logging.getLogger("mc_smart_service")
TOKEN_ENV = "MC_SERVICE_TOKEN"
# The Smart needs a moment to take over the connection. Until then the cloud refuses the recipe.
OPEN_ATTEMPTS = 5
OPEN_RETRY_SECONDS = 3
ServiceClientFactory = Callable[[aiohttp.ClientSession, str, str, Callable[[str], None]], Any]


class ServiceError(Exception):
    """Carries only a short code. Never carries tokens or upstream bodies."""

    def __init__(self, code: str, status: int):
        super().__init__(code)
        self.code = code
        self.status = status


def _client_for(session: aiohttp.ClientSession, jwt: str, companion_app_id: str,
                on_refresh: Callable[[str], None]) -> McClient:
    auth = JwtAuth(session, jwt, companion_app_id, on_refresh=on_refresh)
    return McClient(session, auth)


def _require(body: dict[str, Any], *keys: str) -> None:
    for key in keys:
        value = body.get(key)
        if value is None or value == "":
            raise ServiceError("bad_request", 400)


def _bearer_ok(request: web.Request, expected: str) -> bool:
    header = request.headers.get("Authorization", "")
    if not header.startswith("Bearer "):
        return False
    return hmac.compare_digest(header[len("Bearer "):].encode(), expected.encode())


def create_app(*, service_token: str | None = None,
               client_factory: ServiceClientFactory | None = None) -> web.Application:
    token = service_token if service_token is not None else os.environ.get(TOKEN_ENV, "")
    if not token:
        raise RuntimeError(f"{TOKEN_ENV} is not set; the service refuses to start without it")
    factory = client_factory or _client_for

    @web.middleware
    async def guard(request: web.Request, handler: Callable[[web.Request], Awaitable[web.StreamResponse]]):
        if request.path == "/healthz":
            return await handler(request)
        if not _bearer_ok(request, token):
            return web.json_response({"error": "unauthorized"}, status=401)
        try:
            return await handler(request)
        except ServiceError as err:
            return web.json_response({"error": err.code}, status=err.status)
        except McAuthError:
            # The message of a Lidl or Tecpal error can contain request data: give only the code.
            log.warning("upstream refused a sign-in or refresh")
            return web.json_response({"error": "lidl_refused"}, status=502)
        except (aiohttp.ClientError, TimeoutError):
            log.warning("upstream not reachable")
            return web.json_response({"error": "upstream_unreachable"}, status=502)
        except ValueError:
            return web.json_response({"error": "smart_refused"}, status=409)
        except Exception:  # noqa: BLE001 - never echo the exception text
            log.error("unexpected error (details withheld)")
            return web.json_response({"error": "internal"}, status=500)

    async def healthz(_: web.Request) -> web.Response:
        return web.json_response({"ok": True})

    async def exchange(request: web.Request) -> web.Response:
        body = await _json(request)
        _require(body, "code", "verifier")
        async with aiohttp.ClientSession() as session:
            companion = body.get("companion_app_id") or new_companion_app_id()
            result = await login_with_code(session, str(body["code"]), str(body["verifier"]), companion)
        return web.json_response({
            "jwt": result["jwt"],
            "companion_app_id": result["companion_app_id"],
            "lidl_refresh_token": result.get("lidl_refresh_token"),
        })

    async def pair(request: web.Request) -> web.Response:
        body = await _json(request)
        _require(body, "jwt", "companion_app_id", "qr")
        code = read_pairing_qr(str(body["qr"]))
        async with aiohttp.ClientSession() as session:
            refreshed: dict[str, str] = {}
            client = factory(session, str(body["jwt"]), str(body["companion_app_id"]),
                             lambda new: refreshed.__setitem__("jwt", new))
            command_token = await client.pair_smart(code)
        return web.json_response(_with_jwt({"device_id": code["deviceID"],
                                            "command_token": command_token}, refreshed))

    async def connect(request: web.Request) -> web.Response:
        body = await _json(request)
        _require(body, "jwt", "companion_app_id", "device_id", "command_token")
        async with aiohttp.ClientSession() as session:
            refreshed: dict[str, str] = {}
            client = factory(session, str(body["jwt"]), str(body["companion_app_id"]),
                             lambda new: refreshed.__setitem__("jwt", new))
            await client.connect_smart(str(body["device_id"]), str(body["command_token"]))
        return web.json_response(_with_jwt({"ok": True}, refreshed))

    async def open_recipe(request: web.Request) -> web.Response:
        body = await _json(request)
        _require(body, "jwt", "companion_app_id", "device_id", "command_token", "recipe_id", "title")
        try:
            recipe_id = int(body["recipe_id"])
        except (TypeError, ValueError):
            raise ServiceError("bad_request", 400) from None
        async with aiohttp.ClientSession() as session:
            refreshed: dict[str, str] = {}
            client = factory(session, str(body["jwt"]), str(body["companion_app_id"]),
                             lambda new: refreshed.__setitem__("jwt", new))
            device_id, command_token = str(body["device_id"]), str(body["command_token"])
            await client.connect_smart(device_id, command_token)
            for attempt in range(1, OPEN_ATTEMPTS + 1):
                try:
                    await client.open_recipe(device_id, command_token, recipe_id, str(body["title"]))
                    break
                except McApiError:  # refused, so nothing was delivered
                    if attempt == OPEN_ATTEMPTS:
                        raise
                    await asyncio.sleep(OPEN_RETRY_SECONDS)
        return web.json_response(_with_jwt({"ok": True}, refreshed))

    app = web.Application(middlewares=[guard], client_max_size=64 * 1024)
    app.router.add_get("/healthz", healthz)
    app.router.add_post("/v1/login/exchange", exchange)
    app.router.add_post("/v1/smart/pair", pair)
    app.router.add_post("/v1/smart/connect", connect)
    app.router.add_post("/v1/smart/open-recipe", open_recipe)
    return app


async def _json(request: web.Request) -> dict[str, Any]:
    try:
        body = await request.json()
    except ValueError:
        raise ServiceError("bad_request", 400) from None
    if not isinstance(body, dict):
        raise ServiceError("bad_request", 400)
    return body


def _with_jwt(payload: dict[str, Any], refreshed: dict[str, str]) -> dict[str, Any]:
    """A refreshed JWT goes back to the caller, because the service keeps nothing."""
    if refreshed.get("jwt"):
        payload["jwt"] = refreshed["jwt"]
    return payload


if __name__ == "__main__":  # pragma: no cover - manual start only, no deploy
    web.run_app(create_app(), host="127.0.0.1", port=int(os.environ.get("PORT", "8080")))
