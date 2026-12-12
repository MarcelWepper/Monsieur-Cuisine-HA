"""Targeted coverage tests for remaining gaps in mcbridge/* modules."""
from __future__ import annotations

import asyncio
import json
import struct
import time
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from custom_components.monsieur_cuisine_cloud.mcbridge.account import (
    _amount_label,
    aisle,
    shopping_entries,
    shopping_groups,
)
from custom_components.monsieur_cuisine_cloud.mcbridge.client import (
    JwtAuth,
    McApiError,
    McAuthError,
    McClient,
    TokenAuth,
)
from custom_components.monsieur_cuisine_cloud.mcbridge.grpcstatus import (
    DeviceStatus,
    decode_device_status,
    stream_device_status,
)
from custom_components.monsieur_cuisine_cloud.mcbridge.models import MachineSetting, Step
from custom_components.monsieur_cuisine_cloud.mcbridge.payload import STATUS_PRIVATE
from custom_components.monsieur_cuisine_cloud.mcbridge.recipe_requests import RecipeRequests
from custom_components.monsieur_cuisine_cloud.mcbridge.sources import (
    find_schema_recipe,
    from_html,
    from_simple,
)
from custom_components.monsieur_cuisine_cloud.mcbridge.status import (
    START_LAB,
    TAG_MODE,
    TAG_NTC_TEMPERATURE,
    TAG_TICK_TIME,
    DeviceLiveStatus,
    McStatusError,
    decode_extra_info,
    decode_hexcommand,
    decode_main,
    decode_status,
    extract_main,
    parse_tlv,
)
from custom_components.monsieur_cuisine_cloud.mcbridge.translator import (
    _scale_grams,
    map_ingredient,
    parse_setting,
    split_amounts,
    translate_step,
)


class _Resp:
    def __init__(self, status: int = 200, payload: object = None, text: str = "") -> None:
        self.status = status
        self._payload = payload
        self._text = text

    async def json(self, content_type=None):
        if isinstance(self._payload, Exception):
            raise self._payload
        return self._payload

    async def text(self) -> str:
        return self._text

    async def __aenter__(self):
        return self

    async def __aexit__(self, *args):
        return None


class _Sess:
    def __init__(self, responses: list[_Resp]) -> None:
        self.responses = list(responses)

    def _next(self, *args, **kwargs):
        return self.responses.pop(0)

    get = post = put = patch = delete = request = _next


def test_account_merging_fractions_and_categories() -> None:
    assert _amount_label([{"amount": "500", "unit": "g"}]) == "500 g"
    assert _amount_label([{"amount": "1½", "unit": "EL"}, {"amount": "1/2", "unit": "EL"}]) == "2 el"
    assert _amount_label([{"amount": "1", "unit": "kg"}, {"amount": "250", "unit": "g"}]) == "1250 g"
    assert _amount_label([{"amount": "1", "unit": "l"}, {"amount": "500", "unit": "ml"}]) == "1500 ml"
    assert _amount_label([{"amount": "1/2", "unit": "TL"}, {"amount": "1/3", "unit": "TL"}]) == "5/6 tl"
    assert _amount_label([{"amount": "1", "unit": "TL"}, {"amount": "1/2", "unit": "TL"}]) == "1 1/2 tl"
    assert _amount_label([{"amount": "etwas", "unit": ""}, {"amount": "", "unit": ""}, {"amount": "2", "unit": "g"}])

    raw_shop = {
        "shoppingListRecipes": [
            {
                "id": 10,
                "recipe": {
                    "id": 42,
                    "name": "Tomatensuppe",
                    "ingredients": [
                        {"id": 1, "systemIngredientId": 500, "name": "Tomaten", "amount": "500", "unit": "g", "isTicked": False, "ingredientCategory": {"name": "Gemüse", "order": 1}},
                        {"id": 2, "systemIngredientId": 501, "name": "Tomaten", "amount": "300", "unit": "g", "isTicked": False, "ingredientCategory": {"name": "Gemüse", "order": 1}},
                        {"id": 3, "name": "Salz", "amount": "1", "unit": "TL", "isTicked": True, "ingredientCategory": {"name": "Gewürze", "order": 2}},
                        {"id": 4, "name": "Dup", "amount": "1", "unit": "g", "isTicked": False},
                        {"id": 4, "name": "Dup", "amount": "2", "unit": "g", "isTicked": False},
                        {"name": "", "amount": "", "unit": "", "isTicked": False},
                    ],
                },
            }
        ],
        "shoppingListCustomItems": [
            {"id": 99, "name": "Brot", "isTicked": False},
            {"id": 99, "name": "Brot2", "isTicked": False},
        ],
    }
    cats, recs = shopping_groups(raw_shop)
    assert any(c == "Gemüse" and any("800 g" in e.summary for e in items) for c, items in cats)
    assert recs
    assert shopping_entries(raw_shop)
    assert aisle("", "Milch") != ""


async def test_client_gaps_favorites_display_errors_and_retries() -> None:
    # Async on_refresh for TokenAuth and JwtAuth
    saved: list[str] = []

    async def _async_save(tok: str) -> None:
        saved.append(tok)

    t_auth = TokenAuth(_Sess([_Resp(200, {"access_token": "a1", "refresh_token": "r2", "expires_in": 3600})]), "r1", on_refresh=_async_save)
    assert await t_auth.token() == "a1" and saved == ["r2"]

    j_auth = JwtAuth(_Sess([]), "old", "comp-1", on_refresh=_async_save)
    j_auth.access_token = None
    with patch("custom_components.monsieur_cuisine_cloud.mcbridge.auth.refresh_jwt", AsyncMock(return_value="new-jwt")):
        assert await j_auth.token() == "new-jwt" and saved[-1] == "new-jwt"

    # _request: 401 retry, non-JSON, code != 0, 403 auth error, 500 error
    sess = _Sess([
        _Resp(401, {"code": 401, "message": "expired"}),
        _Resp(200, {"code": 0, "data": {"ok": True}}),
        _Resp(200, ValueError("not json"), text="bad"),
        _Resp(200, {"code": 10000, "message": "bad param"}),
        _Resp(403, {"code": 403, "message": "forbidden"}),
        # get_recipe_for_display: 409/40002 -> get_own_recipe private -> ok
        _Resp(409, {"code": 40002, "message": "private"}),
        _Resp(200, {"code": 0, "data": {"recipe": {"id": 7, "status": STATUS_PRIVATE, "name": "Own"}}}),
        # get_recipe_for_display: 409/40002 -> get_own_recipe draft -> ValueError
        _Resp(409, {"code": 40002, "message": "private"}),
        _Resp(200, {"code": 0, "data": {"recipe": {"id": 8, "status": 1, "name": "Draft"}}}),
        # get_recipe_for_display: 500 -> re-raise McApiError
        _Resp(500, {"code": 500, "message": "boom"}),
        # upload_cover bad ticket + non-200 PUT
        _Resp(200, {"code": 0, "data": {"url": "http://insecure", "mediaId": 1}}),
        _Resp(200, {"code": 0, "data": {"url": "https://s3.example/p", "mediaId": 1}}),
        _Resp(500, {}),
        # pair_smart bad DeviceId + bad token
        _Resp(200, {"code": 0, "data": {"devices": [{"id": "d1", "modelName": "MC3.0"}]}}),
        _Resp(200, {"code": 0, "data": {"DeviceId": "other"}}),
        _Resp(200, {"code": 0, "data": {"devices": [{"id": "d1", "modelName": "MC3.0"}]}}),
        _Resp(200, {"code": 0, "data": {"DeviceId": "d1", "IotCommandToken": ""}}),
    ])
    auth = JwtAuth(sess, "tok", "comp-1", user_id=1)
    with (
        patch("custom_components.monsieur_cuisine_cloud.mcbridge.client.MIN_INTERVAL_S", 0),
        patch("custom_components.monsieur_cuisine_cloud.mcbridge.auth.refresh_jwt", AsyncMock(return_value="tok2")),
    ):
        c = McClient(sess, auth)
        assert c.localized("en-US").language == "en-US"
        assert (await c._request("GET", "test"))["ok"] is True
        with pytest.raises(ValueError):
            await c._request("GET", "bad-json")
        with pytest.raises(McApiError):
            await c._request("GET", "bad-code")
        with pytest.raises(McAuthError):
            await c._request("GET", "forbidden")

        assert (await c.get_recipe_for_display(7))["name"] == "Own"
        with pytest.raises(ValueError):
            await c.get_recipe_for_display(8)
        with pytest.raises(McApiError):
            await c.get_recipe_for_display(9)

        with pytest.raises(ValueError):
            await c.upload_cover(b"x", "details")
        with pytest.raises(ValueError):
            await c.upload_cover(b"x", "details")

        qr = {"deviceID": "d1", "aesKey": "MDEyMzQ1Njc4OWFiY2RlZg==", "iv": "YWJjZGVmMDEyMzQ1Njc4OQ==", "cipherText": "c"}
        with pytest.raises(ValueError):
            await c.pair_smart(qr)
        with pytest.raises(ValueError):
            await c.pair_smart(qr)

        # _companion_id on TokenAuth raises ValueError
        c_tok = McClient(sess, TokenAuth(sess, "r", access_token="a", expires_at=9e12))
        with pytest.raises(ValueError):
            c_tok._companion_id()

        # favorite_recipes: fresh, cached, failure + cached failure
        with patch.object(c, "list_recipes_in_list", AsyncMock(return_value={"bookmarks": [{"recipe": {"id": 1}}]})):
            assert await c.favorite_recipes() == [{"id": 1}]
            assert await c.favorite_recipes() == [{"id": 1}]  # cached
        c._favorites = None
        with patch.object(c, "list_recipes_in_list", AsyncMock(side_effect=McApiError(500, 1, "err"))):
            with pytest.raises(McApiError):
                await c.favorite_recipes()
            with pytest.raises(McApiError):
                await c.favorite_recipes()  # cached failure


def test_translator_sources_and_status_gaps() -> None:
    # translator: Varoma, > max temp, Rechtslauf, Turbo, Rührstufe, half speed, no speed, browning warnings, _scale_grams
    w: list[str] = []
    assert parse_setting("10 Min./Varoma/Stufe 1", w, language="de-DE").temperature == 120
    assert parse_setting("10 min/Varoma/speed 1", w, language="en-US").temperature == 120
    assert parse_setting("10 Min./150 °C/Stufe 1", w, language="de-DE").temperature == 130
    assert parse_setting("10 Min./100 °C/Rechtslauf/Stufe 2,5", w, language="de-DE").speed == 3
    assert parse_setting("10 Min./Rührstufe", w, language="de-DE").speed == 1
    assert parse_setting("5 Sek./Turbo", w, language="de-DE") is None
    assert parse_setting("10 Min./100 °C", w, language="de-DE") is None
    assert translate_step("Wenn nötig 5 Min. bei 120 °C anbraten.", w, language="de-DE")
    assert translate_step("20 Min. bei 130 °C anbraten.", w, language="de-DE")
    assert _scale_grams("250 g Mehl abwiegen") == 250
    assert _scale_grams("1 kg Mehl abwiegen") == 1000
    assert _scale_grams("ca. 250 g Mehl abwiegen") is None
    assert _scale_grams("kein Wasser") is None
    assert map_ingredient("Zucker", "1/2", "Stück", language="en-US")
    split_amounts([Step(title="S", description="300 g Mehl und 100 g Zucker zugeben.", setting=MachineSetting(mode="manual", time_s=60, speed=2))])

    # sources: from_html, find_schema_recipe (@graph, bad json, list @type), from_simple
    assert find_schema_recipe('<script type="application/ld+json">{bad</script>') is None
    html = '<script type="application/ld+json">{"@graph":[{"@type":["Recipe"],"name":"Suppe","recipeIngredient":["100 g Mehl"],"recipeInstructions":[{"@type":"HowToStep","name":"Kochen","text":"5 Min./100 °C/Stufe 1"}]}]}</script>'
    rec = from_html(html, language="de-DE")
    assert rec.title == "Suppe"
    with pytest.raises(ValueError):
        from_html("<html></html>", language="en-US")
    srec = from_simple(
        "Simple",
        ["5 Min./100 °C/Stufe 1 kochen."],
        [{"group": "Teig"}, {"line": "200 g Mehl"}, {"name": "Milch", "amount": 100, "unit": "ml"}],
        language="en-US",
    )
    assert srec.title == "Simple" and srec.serving_unit == "servings"

    # status: kitchen_state branches, extract_main errors, parse_tlv truncated, decode_main errors/tags, decode_extra_info fields, MC0.5 override
    assert DeviceLiveStatus(command_type="done").kitchen_state == "finished"
    assert DeviceLiveStatus(scale_active=True).kitchen_state == "weighing"
    assert DeviceLiveStatus(is_preheat=True).kitchen_state == "preheating"
    assert DeviceLiveStatus().kitchen_state is None

    with pytest.raises(McStatusError):
        extract_main("not-json")
    with pytest.raises(McStatusError):
        extract_main("{}")
    with pytest.raises(McStatusError):
        decode_main("0xzz")
    with pytest.raises(McStatusError):
        decode_main("5aa500")
    with pytest.raises(McStatusError):
        decode_main("beef000000000000")
    assert parse_tlv(b"\x00\x02\x10\x01") == {}

    # TLV with TAG_MODE (7 bytes), TAG_NTC_TEMPERATURE, TAG_TICK_TIME upward (v[2]=1)
    tlv_payload = (
        struct.pack("<HB", TAG_MODE, 7) + struct.pack("<BIBB", 1, 0xFFFFFFFF, 2, 0xFF)
        + struct.pack("<HB", TAG_NTC_TEMPERATURE, 3) + struct.pack("<BH", 0, 88)
        + struct.pack("<HB", TAG_TICK_TIME, 3) + struct.pack("<HB", 45, 1)
    )
    frame = START_LAB + bytes([0, 0x02, 0]) + struct.pack("<HB", len(tlv_payload), 0) + tlv_payload
    st_tlv = decode_hexcommand(json.dumps({"main": "0x" + frame.hex()}))
    assert st_tlv.recipe_id == 0 and st_tlv.current_temp == 88 and st_tlv.elapsed_seconds == 45

    with pytest.raises(McStatusError):
        decode_extra_info("[]")
    assert decode_extra_info(json.dumps({"command": 2})).problems
    st_ex = decode_extra_info(json.dumps({
        "command": 1, "commandType": "RUNNING", "cookMode": 3, "isPreHeat": True,
        "isScaleState": False, "isTurboRunningState": True, "ntcTemperatureValue": 65,
        "temperatureValue": 100, "temperatureUnit": "C", "speedLevel": 3, "isMotorAnti": True,
        "errCode": 0, "isUpwardTimer": True, "runningTime": 30000, "remainingTime": 90000, "totalTime": 120000,
    }))
    assert st_ex.current_temp == 65 and st_ex.target_temp == 100 and st_ex.direction == "links" and st_ex.tick_seconds == 30

    st_ex_cd = decode_extra_info(json.dumps({"remainingTime": 40000, "totalTime": 100000}))
    assert st_ex_cd.tick_seconds == 40 and st_ex_cd.elapsed_seconds == 60

    # MC0.5 raw 5aa5 hex override
    st_mc05 = decode_status(hex_command=frame.hex(), extra_info=json.dumps({"commandType": "START"}), model="MC0.5")
    assert "tlv" in st_mc05.sources


async def test_recipe_requests_and_grpcstatus_gaps() -> None:
    # grpcstatus wire types 5, 1, and unknown wire type 3 + stream_device_status mocked
    raw_ok = bytes([(15 << 3) | 5, 1, 2, 3, 4, (16 << 3) | 1, 1, 2, 3, 4, 5, 6, 7, 8])
    decode_device_status(raw_ok)
    with pytest.raises(ValueError):
        decode_device_status(bytes([(1 << 3) | 3]))

    class _Chan:
        async def __aenter__(self):
            return self

        async def __aexit__(self, *args):
            return None

        def unary_stream(self, method, request_serializer, response_deserializer):
            assert request_serializer(b"a") == b"a"
            assert response_deserializer(b"b") == b"b"

            async def _gen(req, metadata=None):
                yield b""

            return _gen

    with (
        patch("grpc.aio.secure_channel", return_value=_Chan()),
        patch("grpc.ssl_channel_credentials", return_value=object()),
    ):
        items = [s async for s in stream_device_status("tok", 1, "comp-1")]
        assert len(items) == 1

    # RecipeRequests: booting wake, retry on connect error, receive command=2 accept/decline, stale/wrong id, close
    rr = RecipeRequests("comp-1", notify=lambda: None)
    now = int(time.time())
    calls = 0

    async def _connect_flaky() -> None:
        nonlocal calls
        calls += 1
        if calls == 1:
            raise RuntimeError("transient")
        rr.receive(DeviceStatus(device_id="d1", event_timestamp=int(time.time()), iot_connection_status="CONNECT", app_connecting_id="comp-1"))

    with (
        patch("custom_components.monsieur_cuisine_cloud.mcbridge.recipe_requests.BOOT_RETRY_SECONDS", 0.05),
        patch("custom_components.monsieur_cuisine_cloud.mcbridge.recipe_requests.BOOT_ATTEMPTS", 2),
        patch("custom_components.monsieur_cuisine_cloud.mcbridge.recipe_requests.CONNECT_WINDOW_SECONDS", 0.05),
        patch("custom_components.monsieur_cuisine_cloud.mcbridge.recipe_requests.asyncio.sleep", AsyncMock()),
    ):
        res = await rr.ensure_connected("d1", allow_switch=True, fresh_since=now - 5, connect=_connect_flaky, wake=AsyncMock(return_value=True))
        assert res == "connected"

    req = rr.begin("d1", 42, "Suppe")
    # await_existing while timer active
    assert await rr.ensure_connected("d1", allow_switch=False, fresh_since=now, connect=AsyncMock()) == "await_existing"
    # Ignored frames: bad json, wrong command, wrong recipe id, stale timestamp
    rr.receive(DeviceStatus(device_id="d1", event_timestamp=now, app_connecting_id="comp-1", extra_info="bad"))
    rr.receive(DeviceStatus(device_id="d1", event_timestamp=now, app_connecting_id="comp-1", extra_info=json.dumps({"command": 1})))
    rr.receive(DeviceStatus(device_id="d1", event_timestamp=now, app_connecting_id="comp-1", extra_info=json.dumps({"command": 2, "isAllowed": True, "recipeID": 99})))
    rr.receive(DeviceStatus(device_id="d1", event_timestamp=1, app_connecting_id="comp-1", extra_info=json.dumps({"command": 2, "isAllowed": True, "recipeID": 42})))
    assert req.status == "awaiting_confirmation"
    # Accepted!
    rr.receive(DeviceStatus(device_id="d1", event_timestamp=int(time.time()), app_connecting_id="comp-1", extra_info=json.dumps({"command": 2, "isAllowed": True, "recipeID": 42})))
    assert req.status == "accepted"
    # update when no longer pending is ignored
    rr.update("d1", "declined", req)
    assert req.status == "accepted"
    rr.close()


async def test_client_bookmarks_fallback_and_translator_extra() -> None:
    from custom_components.monsieur_cuisine_cloud.mcbridge.translator import _chunks

    # _chunks long multi-sentence text
    long_text = ". ".join([f"Satz Nummer {i} mit etwas Text für die Länge" for i in range(15)]) + "."
    assert len(_chunks(long_text, limit=80)) >= 3

    # translate_step: English unsafe speed/Fahrenheit, remaining time/temp, _HINT merge, _scale_grams step, browning warnings
    w: list[str] = []
    assert translate_step("Cook at 350 °F speed 2.", w, language="en-US")
    assert translate_step("Mix 10 min speed 2 then 5 min.", w, language="en-US")
    assert translate_step("10 Min./100 °C/Stufe 1 kochen. Dabei den Messbecher einsetzen.", w, language="de-DE")
    assert translate_step("250 g Mehl abwiegen.", w, language="de-DE")[0].setting.mode == "scale"
    assert translate_step("20 min at 130 °C brown onions.", w, language="en-US")
    assert translate_step("Brown if needed 5 min at 120 °C.", w, language="en-US")

    # _request_bookmarks 400/90002 fallback to android (success + failure) + _extract_custom_lists / _require_custom_list
    sess = _Sess([
        _Resp(400, {"code": 90002, "message": "need android"}),
        _Resp(200, {"code": 0, "data": {"customFavoritesLists": [{"id": 1, "name": "A"}]}}),
        _Resp(400, {"code": 90002, "message": "need android"}),
        _Resp(500, {"code": 500, "message": "still fail"}),
        _Resp(200, {"code": 0, "data": {"customFavoritesLists": []}}),
    ])
    auth = JwtAuth(sess, "tok", "comp-1", user_id=1)
    with patch("custom_components.monsieur_cuisine_cloud.mcbridge.client.MIN_INTERVAL_S", 0):
        c = McClient(sess, auth)
        assert c._extract_custom_lists("not-a-dict") == []
        assert len(await c.list_custom_lists()) == 1
        with pytest.raises(McApiError):
            await c.list_custom_lists()
        with pytest.raises(ValueError):
            await c._require_custom_list(999)
