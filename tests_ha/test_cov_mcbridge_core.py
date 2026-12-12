"""Coverage tests for mcbridge core: crypto, auth, grpcstatus, smart, recipe_requests, client."""
from __future__ import annotations

import asyncio
import base64
from datetime import date
import json
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch

from cryptography.hazmat.primitives import padding as sym_padding, serialization
from cryptography.hazmat.primitives.asymmetric import rsa
from cryptography.hazmat.primitives.ciphers import Cipher, algorithms, modes
import pytest

from custom_components.monsieur_cuisine_cloud.mcbridge.auth import (
    McAuthError,
    app_login,
    authorize_url,
    exchange_code,
    login_with_code,
    new_companion_app_id,
    new_pkce,
    refresh_jwt,
    refresh_lidl,
    server_public_key,
)
from custom_components.monsieur_cuisine_cloud.mcbridge.client import McApiError, McClient, TokenAuth
from custom_components.monsieur_cuisine_cloud.mcbridge.crypto import decrypt_login_response, encrypt_login_payload
from custom_components.monsieur_cuisine_cloud.mcbridge.grpcstatus import (
    DeviceStatus,
    decode_device_status,
    encode_in_out_request,
    stream_device_status,
)
from custom_components.monsieur_cuisine_cloud.mcbridge.recipe_requests import RecipeRequests
from custom_components.monsieur_cuisine_cloud.mcbridge.smart import (
    connect_request,
    open_recipe_request,
    pairing_request,
    read_pairing_qr,
)


def _rsa_keypair() -> tuple[rsa.RSAPrivateKey, str]:
    priv = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    pub_der = priv.public_key().public_bytes(
        serialization.Encoding.DER,
        serialization.PublicFormat.SubjectPublicKeyInfo,
    )
    return priv, base64.b64encode(pub_der).decode("ascii")


def _aes_encrypt(data: bytes, key: bytes, iv: bytes) -> str:
    padder = sym_padding.PKCS7(128).padder()
    padded = padder.update(data) + padder.finalize()
    ct = Cipher(algorithms.AES(key), modes.CBC(iv)).encryptor()
    return base64.b64encode(ct.update(padded) + ct.finalize()).decode("ascii")


class _FakeResp:
    def __init__(self, status: int = 200, payload: object = None, text: str = "", raw: bytes = b"") -> None:
        self.status = status
        self._payload = payload
        self._text = text
        self._raw = raw

    async def json(self, content_type=None):
        if isinstance(self._payload, Exception):
            raise self._payload
        return self._payload

    async def text(self) -> str:
        return self._text

    async def read(self) -> bytes:
        return self._raw

    async def __aenter__(self):
        return self

    async def __aexit__(self, *args):
        return None


class _FakeSession:
    def __init__(self, responses: list[_FakeResp] | None = None) -> None:
        self.responses = list(responses or [])
        self.calls: list[tuple[str, str, dict]] = []

    def _next(self, method: str, url: str, kwargs: dict) -> _FakeResp:
        self.calls.append((method, url, kwargs))
        return self.responses.pop(0)

    def get(self, url: str, **kwargs):
        return self._next("GET", url, kwargs)

    def post(self, url: str, **kwargs):
        return self._next("POST", url, kwargs)

    def put(self, url: str, **kwargs):
        return self._next("PUT", url, kwargs)

    def patch(self, url: str, **kwargs):
        return self._next("PATCH", url, kwargs)

    def delete(self, url: str, **kwargs):
        return self._next("DELETE", url, kwargs)

    def request(self, method: str, url: str, **kwargs):
        return self._next(method, url, kwargs)


def test_crypto_roundtrip() -> None:
    _priv, pub_b64 = _rsa_keypair()
    payload_b64, iv_b64, x_app_aes, key = encrypt_login_payload(b'{"hello":"world"}', pub_b64)
    assert x_app_aes
    assert decrypt_login_response(payload_b64, iv_b64, key) == b'{"hello":"world"}'


async def test_auth_flows() -> None:
    pkce = new_pkce()
    assert "CountryCode=DE" in authorize_url(pkce, state="s1", country="DE", language="de-DE")
    assert "CountryCode=" not in authorize_url(pkce, state="s1", country="CY", language="en-GB")
    assert new_companion_app_id()

    s_ok = _FakeSession([_FakeResp(200, {"access_token": "a", "id_token": "i", "refresh_token": "r"})])
    assert (await exchange_code(s_ok, "c", pkce.verifier))["access_token"] == "a"
    with pytest.raises(McAuthError):
        await exchange_code(_FakeSession([_FakeResp(400, {"error": "bad"})]), "c", pkce.verifier)

    assert (await refresh_lidl(_FakeSession([_FakeResp(200, {"access_token": "a2"})]), "r"))["access_token"] == "a2"
    with pytest.raises(McAuthError):
        await refresh_lidl(_FakeSession([_FakeResp(401, {"error": "exp"})]), "r")

    _priv, pub_b64 = _rsa_keypair()
    assert await server_public_key(_FakeSession([_FakeResp(200, {"data": {"serverPublicKey": pub_b64}})])) == pub_b64
    with pytest.raises(McAuthError):
        await server_public_key(_FakeSession([_FakeResp(200, {"data": {}})]))

    # app_login & login_with_code
    iv = b"1234567890abcdef"
    captured_key: list[bytes] = []
    orig_encrypt = encrypt_login_payload

    def _spy_encrypt(pt: bytes, pk: str):
        p, iv_b64, x, k = orig_encrypt(pt, pk)
        captured_key.append(k)
        return p, iv_b64, x, k

    class _LoginSession(_FakeSession):
        def post(self, url: str, **kwargs):
            if url.endswith("/api/v2/users/login"):
                ct = _aes_encrypt(json.dumps({"data": {"accessToken": "jwt-1", "user": {"id": 9}}}).encode(), captured_key[-1], iv)
                return _FakeResp(200, {"data": {"payload": ct, "iv": base64.b64encode(iv).decode()}})
            return super().post(url, **kwargs)

    with patch("custom_components.monsieur_cuisine_cloud.mcbridge.auth.encrypt_login_payload", side_effect=_spy_encrypt):
        sess = _LoginSession([
            _FakeResp(200, {"access_token": "at", "id_token": "it", "refresh_token": "rt"}),
            _FakeResp(200, {"data": {"serverPublicKey": pub_b64}}),
        ])
        res = await login_with_code(sess, "code1", pkce.verifier)
        assert res["jwt"] == "jwt-1" and res["user"]["id"] == 9

    # refresh_jwt
    assert await refresh_jwt(_FakeSession([_FakeResp(200, {"data": {"jwt": "new-jwt"}})]), "old") == "new-jwt"
    with pytest.raises(McAuthError):
        await refresh_jwt(_FakeSession([_FakeResp(502, ValueError("not json"))]), "old")


def test_grpcstatus_and_smart() -> None:
    req = encode_in_out_request(42, "comp-1")
    assert b"comp-1" in req

    # Build a protobuf DeviceStatusResponse manually with fields 1..10
    from custom_components.monsieur_cuisine_cloud.mcbridge.grpcstatus import _int64, _string
    raw = b"".join([
        _int64(1, 7),
        _string(2, "smart-1"),
        _string(3, "5AA5"),
        _int64(4, 1700000000),
        _string(5, "CONNECT"),
        _string(6, "comp-1"),
        _string(7, "{}"),
        _string(8, "Kitchen"),
        _string(9, "MC3.0"),
        _int64(10, 3),
    ])
    ds = decode_device_status(raw)
    assert ds.user_id == 7 and ds.device_id == "smart-1" and ds.connected is True and ds.device_type == 3

    # smart.py
    qr = json.dumps({
        "deviceID": "smart-1",
        "aesKey": base64.b64encode(b"0123456789abcdef").decode(),
        "iv": base64.b64encode(b"abcdef0123456789").decode(),
        "cipherText": "opaque",
    })
    parsed = read_pairing_qr(qr)
    assert pairing_request(parsed, "comp-1")["Command"] == "PAIR"
    assert connect_request("smart-1", "comp-1")["Command"] == "CONNECT"
    assert open_recipe_request("smart-1", "comp-1", 42, "Suppe", "de-DE")["Command"] == "EXECUTE"
    for bad in ("", "not-json", json.dumps({"deviceID": "x"}), json.dumps({"deviceID": "\x00", "aesKey": "a", "iv": "b", "cipherText": "c"})):
        with pytest.raises(ValueError):
            read_pairing_qr(bad)


async def test_recipe_request_tracker() -> None:
    events: list[int] = []
    tracker = RecipeRequests("comp-1", notify=lambda: events.append(1))
    import time
    now = int(time.time())
    tracker.receive(DeviceStatus(device_id="d1", event_timestamp=now, iot_connection_status="CONNECT", app_connecting_id="comp-1"))
    assert await tracker.ensure_connected("d1", allow_switch=False, fresh_since=now - 10, connect=AsyncMock()) == "connected"
    assert tracker.connection_attributes("d1")

    req = tracker.begin("d1", 42, "Suppe")
    assert req.status == "awaiting_confirmation"
    with pytest.raises(ValueError):
        tracker.begin("d1", 43, "Andere")
    tracker.receive(DeviceStatus(device_id="d1", event_timestamp=now + 1, iot_connection_status="CONNECT", extra_info=json.dumps({"command": 2, "result": 1})))
    tracker.update("d1", "request_failed", req)
    tracker.clear_connections()
    tracker.receive(DeviceStatus(device_id="d1", event_timestamp=now + 2, iot_connection_status="DISCONNECT"))
    tracker.close()


async def test_mcclient_methods_and_auth() -> None:
    sess = _FakeSession([
        _FakeResp(200, {"code": 0, "data": {"devices": [{"id": "d1"}]}}),
        _FakeResp(200, {"code": 0, "data": {"total": 1, "recipes": [{"id": 7}]}}),
        _FakeResp(200, {"code": 0, "data": {"recipe": {"id": 7, "title": "Suppe"}}}),
        _FakeResp(200, {"code": 0, "data": {"recipe": {"id": 8}}}),
        _FakeResp(200, {"code": 0, "data": {"recipe": {"id": 8}}}),
        _FakeResp(200, {"code": 0, "data": {}}),
        _FakeResp(200, {"code": 0, "data": {"shoppingListRecipes": []}}),
        _FakeResp(200, {"code": 0, "data": {}}),
        _FakeResp(200, {"code": 0, "data": {}}),
        _FakeResp(200, {"code": 0, "data": {}}),
        _FakeResp(200, {"code": 0, "data": {}}),
        _FakeResp(200, {"code": 0, "data": {}}),
        _FakeResp(200, {"code": 0, "data": {}}),
        _FakeResp(200, {"code": 0, "data": {"weeklyPlanner": []}}),
        _FakeResp(200, {"code": 0, "data": {}}),
        _FakeResp(200, {"code": 0, "data": {}}),
        _FakeResp(200, {"code": 0, "data": {"recipes": [], "totalPage": 1}}),
        _FakeResp(200, {"code": 0, "data": {"recipe": {"id": 9, "name": "Cat"}}}),
    ])
    auth = TokenAuth(sess, refresh_token="rt-1", access_token="jwt-1", expires_at=9e12)
    with patch("custom_components.monsieur_cuisine_cloud.mcbridge.client.MIN_INTERVAL_S", 0):
        client = McClient(sess, auth, language="de-DE")
        assert (await client.get_devices())[0]["id"] == "d1"
        assert (await client.list_own_recipes())["total"] == 1
        assert (await client.get_own_recipe(7))["id"] == 7
        assert (await client.create_recipe({"title": "X"}))["id"] == 8
        await client.update_recipe(8, {"title": "Y"})
        await client.trash_recipe(8)
        await client.get_shopping_list()
        await client.add_shopping_recipe(7, "100")
        await client.remove_shopping_recipe(1)
        await client.clear_shopping_list()
        await client.tick_custom_item(1, True)
        await client.tick_shopping_row(1, 2, True)
        await client.delete_custom_item(1)
        await client.get_weekly_planner(1, 2)
        await client.plan_recipe(7, date(2026, 12, 13))
        await client.change_planned([{"id": 1, "status": False}])
        await client.search_catalog("suppe", 1)
        await client.get_recipe(9, web=True)
        assert client.localized("en-US").language == "en-US"

        # Error handling on McClient
        err_sess = _FakeSession([_FakeResp(400, {"code": 10000, "message": "bad"})])
        err_client = McClient(err_sess, TokenAuth(err_sess, refresh_token="r", access_token="j", expires_at=9e12))
        with pytest.raises(McApiError):
            await err_client.get_devices()
