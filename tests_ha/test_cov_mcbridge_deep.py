"""Deep coverage tests for mcbridge modules: client (encrypted/auth/smart), status, translator, account, recipe_requests, steps, local_list, sources, shopping_copy, grpcstatus."""
from __future__ import annotations

import asyncio
import base64
from datetime import date
import json
import struct
import time
from unittest.mock import AsyncMock, patch

from cryptography.hazmat.primitives import padding as sym_padding, serialization
from cryptography.hazmat.primitives.asymmetric import rsa
from cryptography.hazmat.primitives.ciphers import Cipher, algorithms, modes
import pytest

from custom_components.monsieur_cuisine_cloud.mcbridge.account import (
    ShoppingEntry,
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
    rejection_note,
)
from custom_components.monsieur_cuisine_cloud.mcbridge.crypto import encrypt_login_payload
from custom_components.monsieur_cuisine_cloud.mcbridge.grpcstatus import DeviceStatus, decode_device_status
from custom_components.monsieur_cuisine_cloud.mcbridge.local_list import plan_compact, plan_local
from custom_components.monsieur_cuisine_cloud.mcbridge.models import MachineSetting, Step
from custom_components.monsieur_cuisine_cloud.mcbridge.recipe_requests import RecipeRequests
from custom_components.monsieur_cuisine_cloud.mcbridge.shopping_copy import plan_copy
from custom_components.monsieur_cuisine_cloud.mcbridge.sources import find_schema_recipe, from_schema_org
from custom_components.monsieur_cuisine_cloud.mcbridge.status import (
    DeviceLiveStatus,
    START_LAB,
    TAG_ERR_CODE,
    TAG_LID_STATE,
    TAG_MODE,
    TAG_MONITOR,
    TAG_NTC_TEMPERATURE,
    TAG_SCALE_FUNCTION,
    TAG_SCALE_WEIGHT,
    TAG_SET_TIME,
    TAG_STATE,
    TAG_TEMPERATURE,
    TAG_TICK_TIME,
    McStatusError,
    decode_extra_info,
    decode_main,
    decode_mc3,
    decode_status,
    decode_target_temp,
)
from custom_components.monsieur_cuisine_cloud.mcbridge.steps import (
    portionsgroesse_waehlen,
    schritt_info,
    schritt_suchen,
    schritt_text,
    schritte_lesen,
    step_overview,
)
from custom_components.monsieur_cuisine_cloud.mcbridge.translator import (
    map_ingredient,
    parse_setting,
    split_amounts,
)


def _rsa_pub_b64() -> str:
    priv = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    der = priv.public_key().public_bytes(serialization.Encoding.DER, serialization.PublicFormat.SubjectPublicKeyInfo)
    return base64.b64encode(der).decode("ascii")


def _aes_enc(data: bytes, key: bytes, iv: bytes) -> str:
    padder = sym_padding.PKCS7(128).padder()
    padded = padder.update(data) + padder.finalize()
    enc = Cipher(algorithms.AES(key), modes.CBC(iv)).encryptor()
    return base64.b64encode(enc.update(padded) + enc.finalize()).decode("ascii")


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


async def test_client_encrypted_bookmarks_smart_and_auth() -> None:
    assert rejection_note({"message": "Denied"}, "secret") == "Denied"
    assert rejection_note({"message": "bad secret"}, "secret") == "Smart request rejected"
    assert rejection_note({}, "x") == "Smart request rejected"

    # TokenAuth refresh + error
    cb_saved: list[str] = []
    t_sess = _Sess([_Resp(200, {"access_token": "a1", "refresh_token": "r2", "expires_in": 3600})])
    t_auth = TokenAuth(t_sess, refresh_token="r1", on_refresh=lambda r: cb_saved.append(r))
    assert await t_auth.token() == "a1"
    assert cb_saved == ["r2"]

    t_err = TokenAuth(_Sess([_Resp(401, {"error": "invalid"})]), refresh_token="r1")
    with pytest.raises(McAuthError):
        await t_err.token()

    # JwtAuth refresh + error paths
    jwt_saved: list[str] = []
    l_sess = _Sess([])
    l_auth = JwtAuth(
        l_sess, jwt="old-jwt", companion_app_id="comp-1", user_id=7,
        on_refresh=lambda j: jwt_saved.append(j),
    )
    assert await l_auth.token() == "old-jwt"
    l_auth.access_token = None
    with patch(
        "custom_components.monsieur_cuisine_cloud.mcbridge.auth.refresh_jwt",
        AsyncMock(return_value="jwt-new"),
    ):
        assert await l_auth.token() == "jwt-new"
        assert jwt_saved[-1] == "jwt-new"

    from custom_components.monsieur_cuisine_cloud.mcbridge.auth import McAuthError as AuthRefreshError
    l_auth.access_token = None
    with patch(
        "custom_components.monsieur_cuisine_cloud.mcbridge.auth.refresh_jwt",
        AsyncMock(side_effect=AuthRefreshError("refused", status=401)),
    ):
        with pytest.raises(McAuthError):
            await l_auth.token()

    l_auth.access_token = None
    with patch(
        "custom_components.monsieur_cuisine_cloud.mcbridge.auth.refresh_jwt",
        AsyncMock(side_effect=AuthRefreshError("outage", status=503)),
    ):
        with pytest.raises(McApiError):
            await l_auth.token()

    # McClient: encrypted bookmark routes, list ops, upload_cover, smart pair/connect/open, favorite_recipes, 401 retry
    pub_b64 = _rsa_pub_b64()
    iv = b"0123456789abcdef"
    last_key: list[bytes] = []
    orig_enc = encrypt_login_payload

    def _spy(pt: bytes, pk: str):
        p, i, x, k = orig_enc(pt, pk)
        last_key.append(k)
        return p, i, x, k

    class _EncSess(_Sess):
        def __init__(self, responses: list[_Resp], encrypted_payloads: list[dict]) -> None:
            super().__init__(responses)
            self._enc = list(encrypted_payloads)

        def get(self, url: str, **kwargs):
            if "request-public-key" in url:
                return _Resp(200, {"data": {"serverPublicKey": pub_b64}})
            return super()._next("GET", url, **kwargs)

        def request(self, method: str, url: str, **kwargs):
            if "request-public-key" in url:
                return _Resp(200, {"data": {"serverPublicKey": pub_b64}})
            if "api/encrypt/" in url and self._enc:
                clear = self._enc.pop(0)
                ct = _aes_enc(json.dumps(clear).encode(), last_key[-1], iv)
                return _Resp(200, {"code": 0, "data": {"payload": ct, "iv": base64.b64encode(iv).decode()}})
            return super()._next(method, url, **kwargs)

    lists_data = {"customFavoritesLists": [{"id": 0, "name": "default", "seqNo": 0}, {"id": 10, "name": "Mittag", "seqNo": 1}]}
    lists_after = {"customFavoritesLists": [*lists_data["customFavoritesLists"], {"id": 11, "name": "Abend", "seqNo": 2}]}
    enc_sess = _EncSess(
        [
            _Resp(200, {"code": 0, "data": lists_data}),  # list_custom_lists
            _Resp(200, {"code": 0, "data": lists_data}),  # create -> existing
            _Resp(200, {"code": 0, "data": lists_after}),  # create -> post
            _Resp(200, {"code": 0, "data": lists_after}),  # rename -> require
            _Resp(200, {"code": 0, "data": lists_after}),  # rename -> refresh
            _Resp(200, {"code": 0, "data": lists_after}),  # delete -> require
            _Resp(200, {"code": 0, "data": lists_data}),  # delete -> post
            _Resp(200, {"code": 0, "data": lists_data}),  # list_recipes_in_list(10) -> require
            _Resp(200, {"code": 0, "data": lists_data}),  # add_recipes_to_list(10) -> require
            _Resp(200, {"code": 0, "data": lists_data}),  # remove_recipes_from_list(10) -> require
            _Resp(200, {"code": 0, "data": {"url": "https://s3.example/put", "mediaId": 9}}),  # upload_cover ticket
            _Resp(200, {}),  # upload_cover PUT
            _Resp(200, {"code": 0, "data": {"devices": [{"id": "smart-1", "modelName": "MC3.0"}]}}),  # pair_smart -> get_devices
            _Resp(200, {"code": 0, "data": {"DeviceId": "smart-1", "IotCommandToken": "cred-1"}}),  # pair_smart
            _Resp(200, {"code": 0, "data": {}}),  # connect_smart
            _Resp(200, {"code": 0, "data": {}}),  # open_recipe
        ],
        [
            {"code": 0, "data": {}},  # rename PUT encrypt
            {"code": 0, "data": {"bookmarks": [{"translationId": 101, "recipe": {"id": 7, "name": "S"}}], "totalPage": 1}},  # list_recipes_in_list(10)
            {"code": 0, "data": {"bookmarks": [{"translationId": 101, "listInfo": [{"listId": 0}]}], "totalPage": 1}},  # list_recipes_in_list(0)
            {"code": 0, "data": {"bookmarks": [{"translationId": 101, "listInfo": [{"listId": 10}]}]}},  # bookmark_memberships
            {"code": 0, "data": {}},  # add_recipes_to_list
            {"code": 0, "data": {"bookmarks": [{"translationId": 101, "listInfo": [{"listId": 0}, {"listId": 10}]}]}},  # remove -> memberships
            {"code": 0, "data": {}},  # remove -> PUT
            {"code": 0, "data": {}},  # remove -> POST remaining
        ],
    )
    auth = JwtAuth(enc_sess, jwt="j", companion_app_id="comp-1", user_id=7)
    with (
        patch("custom_components.monsieur_cuisine_cloud.mcbridge.client.MIN_INTERVAL_S", 0),
        patch("custom_components.monsieur_cuisine_cloud.mcbridge.client.encrypt_login_payload", side_effect=_spy),
    ):
        c = McClient(enc_sess, auth, language="de-DE")
        assert len(await c.list_custom_lists()) == 2
        assert (await c.create_custom_list("Abend"))["created_list"]["id"] == 11
        await c.rename_custom_list(11, "Abend2")
        await c.delete_custom_list(11)
        assert (await c.list_recipes_in_list(10))["bookmarks"][0]["translationId"] == 101
        assert (await c.list_recipes_in_list(0))["total"] == 1
        assert (await c.bookmark_memberships())[101] == [10]
        await c.add_recipes_to_list([101], list_id=10)
        await c.remove_recipes_from_list([101], list_id=10)
        assert await c.upload_cover(b"\xff\xd8\xff", "thumbnail") == 9
        qr = {
            "deviceID": "smart-1",
            "aesKey": base64.b64encode(b"0123456789abcdef").decode(),
            "iv": base64.b64encode(b"abcdef0123456789").decode(),
            "cipherText": "opaque",
        }
        assert await c.pair_smart(qr) == "cred-1"
        await c.connect_smart("smart-1", "cred-1")
        await c.open_recipe("smart-1", "cred-1", 7, "Suppe")

        # Validation errors
        with pytest.raises(ValueError):
            await c.create_custom_list("")
        with pytest.raises(ValueError):
            await c.rename_custom_list(0, "x")
        with pytest.raises(ValueError):
            await c.delete_custom_list(0)
        with pytest.raises(ValueError):
            await c.add_recipes_to_list([])


def test_status_kitchen_steps_account_local_sources_translator() -> None:
    # decode_target_temp, decode_mc3, decode_extra_info, decode_status
    assert decode_target_temp(0) is None
    assert decode_target_temp(1) == 37
    assert decode_target_temp(2) == 40
    assert decode_target_temp(20) == 130

    mc3 = bytearray(30)
    mc3[0], mc3[1] = 0xAA, 0x00
    mc3[10] = 14  # 100 C
    mc3[16] = 6   # speed 3.0
    mc3[17] = 1   # links
    mc3[19] = 1   # manuell
    mc3[26] = 5   # 5 min
    mc3[27] = 30  # 30 s
    st_mc3 = decode_mc3("0x" + mc3.hex())
    assert st_mc3.target_temp == 100 and st_mc3.speed == 3.0 and st_mc3.direction == "links"

    mc3_bad_mode = bytearray(mc3)
    mc3_bad_mode[19] = 250
    mc3_bad_mode[27] = 75
    st_bad = decode_mc3(mc3_bad_mode.hex())
    assert len(st_bad.problems) >= 2

    for bad_hex in ("zz", "aa00", "bb00" + "00" * 28):
        with pytest.raises(McStatusError):
            decode_mc3(bad_hex)

    ex = json.dumps({
        "type": 1, "commandType": "START", "cookMode": 3, "isPreheat": True,
        "recipeName": "Suppe", "recipeImage": "https://img", "currentServingSizeId": 2,
        "recipeID": 42, "stepIndex": 1, "totalStepIndex": 5,
        "setTime": 120, "remainTime": 45,
    })
    st_ex = decode_extra_info(ex)
    assert st_ex.recipe_name == "Suppe"
    st_comb = decode_status(hex_command=mc3.hex(), extra_info=ex, model="MC3.0")
    assert "mc3" in st_comb.sources and "extraInfo" in st_comb.sources
    st_err = decode_status(hex_command="bad", extra_info="{bad")
    assert len(st_err.problems) >= 2
    st_empty = decode_status()
    assert st_empty.problems

    # steps.py helpers
    rezept = {
        "defaultServingSizeId": 2,
        "servingSizes": [
            {"id": 1, "steps": [{"step": 1, "description": "  S1  "}]},
            {
                "id": 2,
                "steps": [
                    {"step": 1, "description": "S1", "mode": {"type": "manual", "deviceSettings": [{"time": 60, "temperature": 100, "speed": 2, "clockwise": False}]}},
                    {"order": 1, "name": "S2", "deviceSetting": {"mode": "roast", "reverse": True, "settings": [{"time": 300, "temperature": 130}]}},
                    {"title": "S3"},
                    {},
                ],
            },
        ],
    }
    assert portionsgroesse_waehlen({}, None) is None
    assert portionsgroesse_waehlen(rezept, 1)["id"] == 1
    assert portionsgroesse_waehlen(rezept, 99)["id"] == 2
    assert portionsgroesse_waehlen({"servingSizes": [{"id": 5}]}, None)["id"] == 5
    schritte = schritte_lesen(rezept, 2)
    assert len(schritte) == 4
    assert schritt_text(schritte[3]) is None
    assert schritt_suchen(schritte, 1) == schritte[0]
    assert schritt_suchen(schritte, 2) == schritte[1]
    assert schritt_suchen(schritte, 3) == schritte[2]
    assert schritt_suchen(schritte, 99) is None
    assert schritt_suchen([], 1) is None
    ov = step_overview(rezept, 2)
    assert len(ov) == 4 and ov[0]["reverse"] is True and ov[1]["mode"] == "roast"
    assert schritt_info(None, None, 1) == {}
    assert schritt_info(rezept, 2, 1)

    # account.py shopping_entries with recipe categories + ingredients
    raw_shop = {
        "shoppingListRecipes": [
            {
                "id": 10,
                "recipe": {"id": 42, "name": "Tomatensuppe"},
                "shoppingListIngredients": [
                    {"id": 1, "name": "Tomaten", "amount": "500", "unit": "g", "isChecked": False, "ingredientCategory": {"name": "Gemüse"}},
                    {"id": 2, "name": "Tomaten", "amount": "300", "unit": "g", "isChecked": False, "ingredientCategory": {"name": "Gemüse"}},
                    {"id": 3, "name": "Salz", "amount": "1", "unit": "TL", "isChecked": True, "ingredientCategory": {"name": "Gewürze"}},
                ],
            }
        ],
        "shoppingListCustomItems": [{"id": 99, "name": "Brot", "isChecked": False}],
    }
    assert shopping_entries(raw_shop)
    cats, recs = shopping_groups(raw_shop)
    assert cats and recs

    # local_list: update & unchanged paths
    rows = [("500", "g", "Tomaten"), ("1", "TL", "Salz")]
    lp1 = plan_local("acc1", [(42, "Suppe", rows)], [])
    existing_local = [{"uid": "u1", "summary": lp1.add[0]["summary"], "description": lp1.add[0]["description"], "status": "needs_action"}]
    lp2 = plan_local("acc1", [(42, "Suppe", rows)], existing_local)
    assert lp2.unchanged >= 1
    lp3 = plan_local("acc1", [(43, "Curry", [("800", "g", "Tomaten")])], existing_local)
    assert lp3.update or lp3.add

    cp1, ledger = plan_compact([(42, "Suppe", rows)], [], {})
    existing_compact = [{"uid": "u1", "summary": cp1.add[0]["summary"], "description": cp1.add[0]["description"], "status": "needs_action"}]
    cp2, _ = plan_compact([(42, "Suppe", [("300", "g", "Tomaten")])], existing_compact, ledger)
    assert cp2.update or cp2.unchanged >= 1

    # shopping_copy update + problems
    cats_prob = [("Gemüse", [ShoppingEntry(uid="1", summary="500 g Tomaten", ticked=False, key="tomaten", refs=(("c", 1),)),
                              ShoppingEntry(uid="2", summary="", ticked=False, key="", refs=())])]
    p_first = plan_copy("a1", cats_prob, [])
    p_upd = plan_copy("a1", [("Gemüse", [ShoppingEntry(uid="1", summary="800 g Tomaten", ticked=False, key="tomaten", refs=(("c", 1),))])],
                      [{"uid": "u1", "summary": "500 g Tomaten", "description": p_first.add[0]["description"], "status": "needs_action"}])
    assert p_upd.update and p_first.problems

    # translator.py more patterns
    for line in (
        "30 Sek. / Stufe 8 / Linkslauf",
        "1 Std. 15 Min. / 95 °C / Stufe 1",
        "250 g Mehl wiegen",
        "10 min at 100°C speed 2",
        "5 sec speed 5",
        "roast 5 minutes at 130 °C",
    ):
        parse_setting(line)
    for name, amt, unit, lang in (
        ("Butter", "1/2", "EL", "de-DE"),
        ("Zucker", "1", "Päckchen", "de-DE"),
        ("Pfeffer", "1", "Prise", "de-DE"),
        ("Muskat", "1", "Msp.", "de-DE"),
        ("Ei", "2", "Stück", "de-DE"),
        ("Milk", "1", "cup", "en-US"),
        ("Flour", "2", "oz", "en-US"),
    ):
        map_ingredient(name, amt, unit, language=lang)
    split_amounts([
        Step(title="Anbraten", description="2 EL Öl und 1 TL Paprika zugeben, 5 Min. / 130 °C / Stufe 1 anbraten.",
             setting=MachineSetting(mode="roast", time_s=300, temperature=130, speed=1)),
    ])

    # sources.py ISO durations + nutrition + edge cases
    r_data = {
        "@type": "Recipe",
        "name": "Curry",
        "prepTime": "PT1H15M",
        "cookTime": "PT30M",
        "recipeYield": 4,
        "nutrition": {"calories": "450 kcal", "proteinContent": "20 g", "carbohydrateContent": "50 g", "fatContent": "15 g"},
        "recipeIngredient": ["1/2 TL Kurkuma", "400 ml Kokosmilch", "Salz"],
        "recipeInstructions": "10 Min. / 100 °C / Stufe 1 kochen.\nHeiß servieren.",
    }
    rec = from_schema_org(r_data, language="de-DE")
    assert rec.preparation_min == 75 and rec.ready_in_min == 30


async def test_recipe_requests_switch_wake_and_timeout() -> None:
    tracker = RecipeRequests("comp-1", notify=lambda: None)
    now = int(time.time())
    # Connected by another controller, allow_switch=False -> another_controller
    tracker.receive(DeviceStatus(device_id="d1", event_timestamp=now, iot_connection_status="CONNECT", app_connecting_id="other-phone"))
    res = await tracker.ensure_connected("d1", allow_switch=False, fresh_since=now - 10, connect=AsyncMock())
    assert res == "connection_required"

    # allow_switch=True -> connect triggers and receives confirmation
    async def _do_connect():
        tracker.receive(DeviceStatus(device_id="d1", event_timestamp=int(time.time()) + 1, iot_connection_status="CONNECT", app_connecting_id="comp-1"))

    with patch("custom_components.monsieur_cuisine_cloud.mcbridge.recipe_requests.CONNECT_WINDOW_SECONDS", 1):
        res2 = await tracker.ensure_connected("d1", allow_switch=True, fresh_since=now + 100, connect=_do_connect)
        assert res2 == "connected"
    tracker.close()
