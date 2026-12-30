"""Tests for the stateless Smart service (H024). Only fakes: no request to Lidl, no real account."""
from __future__ import annotations

import asyncio
import logging
import sys
from pathlib import Path

# Import aiohttp before any test module puts the integration folder first on sys.path:
# its http.py would otherwise shadow the standard library's http package.
import aiohttp.test_utils  # noqa: E402,F401
import http.cookies  # noqa: E402,F401
import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from aiohttp.test_utils import TestClient, TestServer  # noqa: E402

from service import smart_service  # noqa: E402

TOKEN = "service-test-token"
JWT = "JWT-SECRET-VALUE-12345"
CMD = "CMD-SECRET-VALUE-67890"


class FakeClient:
    def __init__(self, on_refresh, *, fail: Exception | None = None):
        self.on_refresh = on_refresh
        self.fail = fail
        self.calls: list[tuple] = []

    async def connect_smart(self, device_id, command_token):
        self.calls.append(("connect", device_id))
        if self.fail:
            raise self.fail
        self.on_refresh("JWT-NEW-VALUE-99999")

    async def open_recipe(self, device_id, command_token, recipe_id, title):
        self.calls.append(("open", device_id, recipe_id, title))
        if self.fail:
            raise self.fail

    async def pair_smart(self, code):
        self.calls.append(("pair", code.get("deviceID")))
        return CMD


def run(coro):
    return asyncio.run(coro)


async def _client(factory):
    server = TestServer(smart_service.create_app(service_token=TOKEN, client_factory=factory))
    client = TestClient(server)
    await client.start_server()
    return client


def _auth():
    return {"Authorization": f"Bearer {TOKEN}"}


def test_refuses_to_start_without_token(monkeypatch):
    monkeypatch.delenv(smart_service.TOKEN_ENV, raising=False)
    with pytest.raises(RuntimeError):
        smart_service.create_app()


def test_no_or_wrong_token_is_unauthorized():
    async def scenario():
        client = await _client(lambda *a: FakeClient(a[3]))
        try:
            r1 = await client.post("/v1/smart/connect", json={})
            r2 = await client.post("/v1/smart/connect", json={}, headers={"Authorization": "Bearer wrong"})
            assert r1.status == 401 and r2.status == 401
            assert (await r2.json()) == {"error": "unauthorized"}
        finally:
            await client.close()
    run(scenario())


def test_open_recipe_connects_then_opens_and_returns_no_secret():
    fakes: list[FakeClient] = []

    def factory(session, jwt, companion, on_refresh):
        fake = FakeClient(on_refresh)
        fakes.append(fake)
        return fake

    async def scenario():
        client = await _client(factory)
        try:
            body = {"jwt": JWT, "companion_app_id": "app-1", "device_id": "dev-1",
                    "command_token": CMD, "recipe_id": 42, "title": "Pasta"}
            r = await client.post("/v1/smart/open-recipe", json=body, headers=_auth())
            assert r.status == 200
            out = await r.json()
            # A refreshed JWT goes back; the command token never does.
            assert out == {"ok": True, "jwt": "JWT-NEW-VALUE-99999"}
            assert CMD not in str(out)
            assert fakes[0].calls == [("connect", "dev-1"), ("open", "dev-1", 42, "Pasta")]
        finally:
            await client.close()
    run(scenario())


@pytest.mark.parametrize("refusals", [2, 99])
def test_open_recipe_waits_until_the_smart_took_over_the_connection(monkeypatch, refusals):
    monkeypatch.setattr(smart_service, "OPEN_RETRY_SECONDS", 0)
    fakes: list[FakeClient] = []

    class Slow(FakeClient):
        async def open_recipe(self, *args):
            await super().open_recipe(*args)
            if len(self.calls) - 1 <= refusals:
                raise smart_service.McApiError(400)

    def factory(session, jwt, companion, on_refresh):
        fakes.append(Slow(on_refresh))
        return fakes[-1]

    async def scenario():
        client = await _client(factory)
        try:
            body = {"jwt": JWT, "companion_app_id": "app-1", "device_id": "dev-1",
                    "command_token": CMD, "recipe_id": 42, "title": "Pasta"}
            return (await client.post("/v1/smart/open-recipe", json=body, headers=_auth())).status
        finally:
            await client.close()

    status = run(scenario())
    opened = [call for call in fakes[0].calls if call[0] == "open"]
    assert (status, len(opened)) == ((200, 3) if refusals == 2 else (500, smart_service.OPEN_ATTEMPTS))


def test_missing_fields_are_bad_requests():
    async def scenario():
        client = await _client(lambda *a: FakeClient(a[3]))
        try:
            r = await client.post("/v1/smart/open-recipe", json={"jwt": JWT}, headers=_auth())
            assert r.status == 400
            assert (await r.json()) == {"error": "bad_request"}
        finally:
            await client.close()
    run(scenario())


def test_errors_never_echo_tokens_or_log_them(caplog):
    caplog.set_level(logging.DEBUG)

    def factory(session, jwt, companion, on_refresh):
        return FakeClient(on_refresh, fail=RuntimeError(f"upstream said {JWT} and {CMD}"))

    async def scenario():
        client = await _client(factory)
        try:
            body = {"jwt": JWT, "companion_app_id": "app-1", "device_id": "dev-1",
                    "command_token": CMD, "recipe_id": 1, "title": "x"}
            r = await client.post("/v1/smart/open-recipe", json=body, headers=_auth())
            text = await r.text()
            assert r.status == 500
            assert JWT not in text and CMD not in text
        finally:
            await client.close()
    run(scenario())
    logged = " ".join(rec.getMessage() for rec in caplog.records)
    assert JWT not in logged and CMD not in logged


def test_connect_returns_refreshed_jwt_for_the_app_to_keep():
    async def scenario():
        client = await _client(lambda session, jwt, companion, on_refresh: FakeClient(on_refresh))
        try:
            body = {"jwt": JWT, "companion_app_id": "app-1", "device_id": "dev-1", "command_token": CMD}
            out = await (await client.post("/v1/smart/connect", json=body, headers=_auth())).json()
            assert out["jwt"] == "JWT-NEW-VALUE-99999"
        finally:
            await client.close()
    run(scenario())


def test_healthz_needs_no_token_and_says_nothing_secret():
    async def scenario():
        client = await _client(lambda *a: FakeClient(a[3]))
        try:
            r = await client.get("/healthz")
            assert r.status == 200 and (await r.json()) == {"ok": True}
        finally:
            await client.close()
    run(scenario())
