"""Coverage tests for recipe_panel.py, recipe_edit.py, recipe_services.py, and recipe_fetch.py."""
from __future__ import annotations

import base64
from datetime import date, timedelta
import io
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch

import aiohttp
from PIL import Image
import pytest
import voluptuous as vol
from homeassistant.core import Context, HomeAssistant
from homeassistant.exceptions import HomeAssistantError, ServiceValidationError, Unauthorized
from homeassistant.helpers import device_registry as dr, entity_registry as er
from homeassistant.setup import async_setup_component

from custom_components.monsieur_cuisine_cloud.const import DOMAIN
from custom_components.monsieur_cuisine_cloud.mcbridge.client import McApiError
from custom_components.monsieur_cuisine_cloud.mcbridge.models import Recipe
from custom_components.monsieur_cuisine_cloud.recipe_edit import (
    apply,
    edit_command,
    editable_view,
    media_id,
    options,
    rewrite_would_lose,
)
from custom_components.monsieur_cuisine_cloud.recipe_fetch import (
    MAX_RECIPE_PAGE,
    PublicResolver,
    address_allowed,
    check_public,
    fetch_recipe_page,
)
from custom_components.monsieur_cuisine_cloud.recipe_panel import (
    _catalog_view,
    _shopping_view,
    _summary,
    account_allowed,
    run_command,
)

BASE = "custom_components.monsieur_cuisine_cloud.mcbridge.client.McClient"


def _jpeg_b64() -> str:
    buf = io.BytesIO()
    Image.new("RGB", (16, 16), (120, 40, 20)).save(buf, format="JPEG")
    return base64.b64encode(buf.getvalue()).decode("ascii")


def _sample_recipe_dict() -> dict:
    return {
        "title": "Tomatensuppe",
        "description": "Schnell und cremig",
        "servings": 4,
        "serving_unit": "Portionen",
        "preparation_min": 10,
        "ready_in_min": 25,
        "groups": [
            {
                "name": "",
                "ingredients": [
                    {"name": "Tomaten", "amount": "500", "unit": "g"},
                    {"name": "Öl", "amount": "1,5", "unit": "EL"},
                    {"name": "Brühe", "amount": "0.5", "unit": "l"},
                ],
            }
        ],
        "steps": [
            {"title": "Kochen", "description": "Kochen", "setting": {"mode": "cooking", "time_s": 600, "temperature": 100, "speed": 2}},
            {"title": "", "description": "Abschmecken und servieren", "setting": None},
        ],
        "complexity_id": 99,
        "category_ids": [],
    }


def _stored_own(recipe_id: int = 7, status: str = "private-publish") -> dict:
    return {
        "id": recipe_id,
        "title": "Tomatensuppe",
        "description": "Lecker",
        "language": "de-DE",
        "status": status,
        "complexity": {"id": 99},
        "categories": [],
        "detailsImage": {"landscapeMedia": {"id": "m1", "url": "https://img.example/d.jpg"}, "landscapeIsAiGenerated": True},
        "thumbnail": {"landscapeMedia": {"id": "m2", "url": "https://img.example/t.jpg"}},
        "servingSizes": [
            {
                "id": 100,
                "amount": 4,
                "servingUnit": "Portionen",
                "preparationTime": 10,
                "readyInTime": 25,
                "ingredientGroups": [
                    {"name": "Zutaten", "ingredients": [{"name": "Tomaten", "amount": "500", "unit": "g"}]}
                ],
                "steps": [
                    {"title": "Kochen", "description": "10 Min. / 100 °C / Stufe 2", "mode": {}},
                ],
            }
        ],
    }


class _Conn:
    def __init__(self, user) -> None:
        self.user = user
        self.results: list[tuple[int, object]] = []

    def send_result(self, msg_id: int, payload: object) -> None:
        self.results.append((msg_id, payload))

    def context(self, msg: dict) -> Context:
        return Context(user_id=self.user.id if self.user else None)


async def _setup(hass: HomeAssistant, config_entry) -> None:
    assert await async_setup_component(hass, "http", {})
    config_entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(config_entry.entry_id)
    await hass.async_block_till_done()


# ---------------------------------------------------------------------------
# recipe_fetch.py
# ---------------------------------------------------------------------------

def test_address_allowed_variants() -> None:
    assert address_allowed("8.8.8.8") is True
    assert address_allowed("127.0.0.1") is False
    assert address_allowed("192.168.1.1") is False
    assert address_allowed("224.0.0.1") is False
    assert address_allowed("not-an-ip") is False
    assert address_allowed("::ffff:8.8.8.8") is True
    assert address_allowed("::ffff:10.0.0.1") is False
    assert address_allowed("64:ff9b::1") is False
    assert address_allowed("fec0::1") is False
    assert address_allowed("2606:4700:4700::1111") is True


async def test_public_resolver_and_check_public(hass: HomeAssistant) -> None:
    resolver = PublicResolver()
    with patch.object(resolver._inner, "resolve", AsyncMock(return_value=[{"host": "127.0.0.1"}, {"host": "93.184.216.34"}])):
        found = await resolver.resolve("example.com", 443)
        assert found == [{"host": "93.184.216.34"}]
    with patch.object(resolver._inner, "resolve", AsyncMock(return_value=[{"host": "10.0.0.1"}])):
        with pytest.raises(OSError):
            await resolver.resolve("local.test", 80)
    await resolver.close()

    with pytest.raises(HomeAssistantError):
        await check_public(hass, "ftp://example.com/a")
    with pytest.raises(HomeAssistantError):
        await check_public(hass, "http://[bad")
    with patch.object(hass.loop, "getaddrinfo", AsyncMock(side_effect=OSError("dns"))):
        with pytest.raises(HomeAssistantError):
            await check_public(hass, "https://example.com")
    with patch.object(hass.loop, "getaddrinfo", AsyncMock(return_value=[(2, 1, 6, "", ("192.168.1.5", 443))])):
        with pytest.raises(HomeAssistantError):
            await check_public(hass, "https://example.com")


async def test_fetch_recipe_page_redirect_ok_and_errors(hass: HomeAssistant) -> None:
    class _Content:
        def __init__(self, chunks: list[bytes]) -> None:
            self._chunks = chunks

        async def iter_chunked(self, size: int):
            for c in self._chunks:
                yield c

    class _Resp:
        def __init__(self, status: int, chunks: list[bytes], headers: dict | None = None, url: str = "https://example.com/r") -> None:
            from yarl import URL
            self.status = status
            self.headers = headers or {}
            self.url = URL(url)
            self.charset = "utf-8"
            self.content = _Content(chunks)

        def raise_for_status(self) -> None:
            if self.status >= 400:
                raise aiohttp.ClientError("http")

        async def __aenter__(self):
            return self

        async def __aexit__(self, *args):
            return None

    responses = [
        _Resp(302, [], headers={"Location": "/final"}),
        _Resp(200, [b"<html>OK</html>"]),
    ]

    class _Sess:
        def __init__(self, *args, **kwargs) -> None:
            pass

        def get(self, *args, **kwargs):
            return responses.pop(0)

        async def __aenter__(self):
            return self

        async def __aexit__(self, *args):
            return None

    with (
        patch("custom_components.monsieur_cuisine_cloud.recipe_fetch.check_public", AsyncMock()),
        patch("custom_components.monsieur_cuisine_cloud.recipe_fetch.aiohttp.ClientSession", _Sess),
    ):
        text = await fetch_recipe_page(hass, "https://example.com/start")
        assert text == "<html>OK</html>"

    # Too large
    responses.append(_Resp(200, [b"x" * (MAX_RECIPE_PAGE + 1)]))
    with (
        patch("custom_components.monsieur_cuisine_cloud.recipe_fetch.check_public", AsyncMock()),
        patch("custom_components.monsieur_cuisine_cloud.recipe_fetch.aiohttp.ClientSession", _Sess),
    ):
        with pytest.raises(HomeAssistantError):
            await fetch_recipe_page(hass, "https://example.com/big")

    # Too many redirects
    responses.extend([_Resp(302, [], headers={"Location": "/loop"}) for _ in range(5)])
    with (
        patch("custom_components.monsieur_cuisine_cloud.recipe_fetch.check_public", AsyncMock()),
        patch("custom_components.monsieur_cuisine_cloud.recipe_fetch.aiohttp.ClientSession", _Sess),
    ):
        with pytest.raises(HomeAssistantError):
            await fetch_recipe_page(hass, "https://example.com/loop")

    # ClientError
    responses.clear()
    responses.append(_Resp(500, []))
    with (
        patch("custom_components.monsieur_cuisine_cloud.recipe_fetch.check_public", AsyncMock()),
        patch("custom_components.monsieur_cuisine_cloud.recipe_fetch.aiohttp.ClientSession", _Sess),
    ):
        with pytest.raises(HomeAssistantError):
            await fetch_recipe_page(hass, "https://example.com/err")


# ---------------------------------------------------------------------------
# recipe_edit.py
# ---------------------------------------------------------------------------

async def test_recipe_edit_helpers_and_commands(hass: HomeAssistant) -> None:
    opts_de = options("de-DE")
    opts_en = options("en-US")
    assert "Stück" in opts_de["units"]
    assert "tbsp" in opts_en["units"]

    r = Recipe(title="Alt", language="de-DE", complexity_id=99)
    applied = apply(r, _sample_recipe_dict())
    assert applied.title == "Tomatensuppe"
    assert applied.groups[0].name == "Zutaten"
    assert applied.steps[1].title == "Abschmecken und servieren"

    bad = _sample_recipe_dict()
    bad["complexity_id"] = 99999
    with pytest.raises(vol.Invalid):
        apply(Recipe(title="X", language="de-DE", complexity_id=99), bad)

    assert rewrite_would_lose({"servingSizes": [{}, {}]}) is True
    assert rewrite_would_lose({"servingSizes": [{"steps": [{"ingredients": [{"name": "x"}]}]}]}) is True
    assert rewrite_would_lose(_stored_own()) is False
    assert media_id({"landscapeMedia": {"id": "abc"}}) == "abc"
    assert media_id({"landscapeMediaId": "def"}) == "def"
    assert media_id(None) is None
    assert editable_view(_stored_own())["editable"] is True

    client = MagicMock()
    client.language = "de-DE"
    client.create_recipe = AsyncMock(return_value={"id": 55})
    client.get_own_recipe = AsyncMock(return_value=_stored_own(55))
    client.upload_cover = AsyncMock(return_value="media-1")
    client.update_recipe = AsyncMock(return_value={})
    client.trash_recipe = AsyncMock(return_value={})

    new_info = await edit_command(hass, client, {"action": "recipe_new"})
    assert new_info["serving_unit"] == "Portionen"

    # Create private with split_amounts and auto default cover
    created = await edit_command(hass, client, {
        "action": "recipe_create", "recipe": _sample_recipe_dict(), "private": True, "split_amounts": True,
    })
    assert created == {"recipe_id": 55, "status": "private-publish", "complete": True}

    # Create with explicit cover and invalid cover
    created_cover = await edit_command(hass, client, {
        "action": "recipe_create", "recipe": _sample_recipe_dict(), "private": False,
        "private_cover": {"details": _jpeg_b64(), "thumbnail": _jpeg_b64()},
    })
    assert created_cover["recipe_id"] == 55
    with pytest.raises(HomeAssistantError):
        await edit_command(hass, client, {
            "action": "recipe_create", "recipe": _sample_recipe_dict(),
            "private_cover": {"details": "not-jpeg", "thumbnail": "not-jpeg"},
        })

    # Validation / missing times / missing content / create error / post-create error
    with pytest.raises(HomeAssistantError):
        await edit_command(hass, client, {"action": "recipe_create", "recipe": {}})
    no_time = _sample_recipe_dict()
    no_time["preparation_min"] = 0
    with pytest.raises(HomeAssistantError):
        await edit_command(hass, client, {"action": "recipe_create", "recipe": no_time, "private": True})
    no_steps = _sample_recipe_dict()
    no_steps["steps"] = []
    with pytest.raises(HomeAssistantError):
        await edit_command(hass, client, {"action": "recipe_create", "recipe": no_steps, "private": True})

    client.create_recipe = AsyncMock(side_effect=McApiError(500, message="boom"))
    with pytest.raises(HomeAssistantError):
        await edit_command(hass, client, {"action": "recipe_create", "recipe": _sample_recipe_dict()})

    client.create_recipe = AsyncMock(return_value={"id": 56})
    client.upload_cover = AsyncMock(side_effect=McApiError(500, message="up"))
    partial = await edit_command(hass, client, {"action": "recipe_create", "recipe": _sample_recipe_dict(), "private": True})
    assert partial["complete"] is False

    # recipe_get, recipe_save, recipe_delete
    client.upload_cover = AsyncMock(return_value="media-2")
    with pytest.raises(HomeAssistantError):
        await edit_command(hass, client, {"action": "recipe_get"})
    got = await edit_command(hass, client, {"action": "recipe_get", "recipe_id": 55})
    assert got["title"] == "Tomatensuppe"
    saved = await edit_command(hass, client, {
        "action": "recipe_save", "recipe_id": 55, "recipe": _sample_recipe_dict(),
        "private": True, "new_cover": True, "split_amounts": True,
    })
    assert saved["title"] == "Tomatensuppe"
    deleted = await edit_command(hass, client, {"action": "recipe_delete", "recipe_id": 55})
    assert deleted == {"deleted": 55}

    client.trash_recipe = AsyncMock(side_effect=McApiError(500, message="del"))
    with pytest.raises(HomeAssistantError):
        await edit_command(hass, client, {"action": "recipe_delete", "recipe_id": 55})

    client.get_own_recipe = AsyncMock(return_value={"servingSizes": [{}, {}]})
    with pytest.raises(HomeAssistantError):
        await edit_command(hass, client, {"action": "recipe_save", "recipe_id": 55, "recipe": _sample_recipe_dict()})


# ---------------------------------------------------------------------------
# recipe_panel.py + recipe_services.py
# ---------------------------------------------------------------------------

async def test_panel_commands_end_to_end(hass: HomeAssistant, config_entry, mock_cloud, hass_admin_user, hass_read_only_user) -> None:
    await _setup(hass, config_entry)
    eid = config_entry.entry_id
    admin = _Conn(hass_admin_user)
    ro = _Conn(hass_read_only_user)

    assert account_allowed(hass, None, eid, "read") is False
    assert account_allowed(hass, hass_admin_user, eid, "read") is True

    # accounts
    await run_command(hass, admin, {"id": 1, "action": "accounts"})
    assert admin.results[-1][1][0]["id"] == eid
    await run_command(hass, ro, {"id": 2, "action": "accounts"})

    # _summary & _catalog_view & _shopping_view helpers
    s = _summary({"id": 1, "name": "Suppe", "thumbnail": {"landscape": "https://a/b.jpg"}, "servingSize": {"amount": 2, "servingUnit": "P"}})
    assert s["image"] == "https://a/b.jpg"
    cv = _catalog_view({"id": 1, "title": "Suppe", "rating": 4.5, "servingSizes": [{"amount": 2, "steps": [{"title": "S", "description": "D", "mode": {"x": 1}}], "ingredientGroups": [{"ingredients": [{"amount": "1", "unit": "g", "name": "Salz"}]}]}]})
    assert cv["ratings"] == {"rating": 4.5}
    sv = _shopping_view({"shoppingListRecipes": [{"id": 10, "recipe": {"id": 42, "name": "Suppe"}}], "shoppingListIngredients": []})
    assert sv["listed"] == [42]

    # catalog_get
    with patch(f"{BASE}.get_recipe", AsyncMock(return_value={"id": 9, "title": "Cat", "servingSizes": []})):
        await run_command(hass, admin, {"id": 3, "action": "catalog_get", "account": eid, "recipe_id": 9})
        assert admin.results[-1][1]["title"] == "Cat"
    with pytest.raises(HomeAssistantError):
        await run_command(hass, admin, {"id": 4, "action": "catalog_get", "account": eid})
    with patch(f"{BASE}.get_recipe", AsyncMock(side_effect=McApiError(404, message="nope"))):
        with pytest.raises(HomeAssistantError):
            await run_command(hass, admin, {"id": 5, "action": "catalog_get", "account": eid, "recipe_id": 9})

    # search (own + catalog + favorites + incomplete)
    own_page = {"total": 2, "recipes": [_stored_own(7), _stored_own(8)]}
    cat_page = {"totalPage": 2, "recipes": [{"id": 7, "title": "Tomatensuppe", "source": "official", "url": "https://mc/7"}, {"id": 99, "title": "Tomatensuppe Extra", "source": "member"}]}
    with (
        patch(f"{BASE}.list_own_recipes", AsyncMock(return_value=own_page)),
        patch(f"{BASE}.favorite_recipes", AsyncMock(return_value=[{"id": 7, "title": "Tomatensuppe"}])),
        patch(f"{BASE}.search_catalog", AsyncMock(return_value=cat_page)),
    ):
        await run_command(hass, admin, {"id": 6, "action": "search", "account": eid, "query": "Tomate", "page": 1, "include_catalog": True})
        res = admin.results[-1][1]
        assert res["has_more"] is True and len(res["items"]) == 3
    with (
        patch(f"{BASE}.list_own_recipes", AsyncMock(return_value=own_page)),
        patch(f"{BASE}.favorite_recipes", AsyncMock(side_effect=McApiError(500, message="f"))),
        patch(f"{BASE}.search_catalog", AsyncMock(side_effect=McApiError(500, message="c"))),
    ):
        await run_command(hass, admin, {"id": 7, "action": "search", "account": eid, "query": "Tomate", "page": 1, "include_catalog": True})
        assert set(admin.results[-1][1]["incomplete"]) == {"favorite", "catalog"}

    # lists, list_memberships, list_recipes, list_create, list_rename, list_delete, list_add, list_remove
    with (
        patch(f"{BASE}.list_custom_lists", AsyncMock(return_value=[{"id": 10, "name": "Mittag", "recipeCount": 1, "coverPhoto": ["https://a/1.jpg"]}])),
        patch(f"{BASE}.bookmark_memberships", AsyncMock(return_value={101: [0, 10]})),
        patch(f"{BASE}.list_recipes_in_list", AsyncMock(return_value={"bookmarks": [{"translationId": 101, "recipe": {"id": 7, "title": "Suppe"}, "listInfo": [{"listId": 10}]}], "total": 1, "totalPage": 1})),
        patch(f"{BASE}.create_custom_list", AsyncMock(return_value={"created_list": {"id": 11, "name": "Neu"}})),
        patch(f"{BASE}.rename_custom_list", AsyncMock()),
        patch(f"{BASE}.delete_custom_list", AsyncMock()),
        patch(f"{BASE}.add_recipes_to_list", AsyncMock()),
        patch(f"{BASE}.remove_recipes_from_list", AsyncMock()),
        patch(f"{BASE}.get_own_recipe", AsyncMock(return_value={"id": 7, "translationId": 101})),
    ):
        await run_command(hass, admin, {"id": 8, "action": "lists", "account": eid})
        assert admin.results[-1][1][0]["id"] == 10
        await run_command(hass, admin, {"id": 9, "action": "list_memberships", "account": eid})
        assert admin.results[-1][1] == {"101": [0, 10]}
        await run_command(hass, admin, {"id": 10, "action": "list_recipes", "account": eid, "list_id": 10, "page": 1})
        assert admin.results[-1][1]["total"] == 1
        await run_command(hass, admin, {"id": 11, "action": "list_create", "account": eid, "name": "Neu"})
        assert admin.results[-1][1]["id"] == 11
        await run_command(hass, admin, {"id": 12, "action": "list_rename", "account": eid, "list_id": 10, "name": "Alt"})
        await run_command(hass, admin, {"id": 13, "action": "list_delete", "account": eid, "list_id": 10})
        await run_command(hass, admin, {"id": 14, "action": "list_add", "account": eid, "list_id": 10, "recipe_id": 7})
        assert admin.results[-1][1]["translation_id"] == 101
        await run_command(hass, admin, {"id": 15, "action": "list_remove", "account": eid, "list_id": 10, "translation_id": 101})

    # cover (repair + publish_only + custom cover)
    with (
        patch(f"{BASE}.get_own_recipe", AsyncMock(return_value=_stored_own(7))),
        patch(f"{BASE}.upload_cover", AsyncMock(return_value="m3")),
        patch(f"{BASE}.update_recipe", AsyncMock()),
    ):
        await run_command(hass, admin, {"id": 16, "action": "cover", "account": eid, "recipe_id": 7, "private": True})
        assert admin.results[-1][1]["status"] == "private-publish"
        await run_command(hass, admin, {"id": 17, "action": "cover", "account": eid, "recipe_id": 7})
        assert admin.results[-1][1]["status"] == "private-publish"

    # shopping, remove_recipe, clear
    shopping_data = {"shoppingListRecipes": [{"id": 500, "recipe": {"id": 7, "name": "Suppe"}}], "shoppingListIngredients": []}
    mock_cloud["shopping"].return_value = shopping_data
    runtime = hass.config_entries.async_get_entry(eid).runtime_data
    await runtime["account"].async_refresh()
    await run_command(hass, admin, {"id": 18, "action": "shopping", "account": eid})
    version = admin.results[-1][1]["version"]
    with (
        patch(f"{BASE}.remove_shopping_recipe", AsyncMock()),
        patch(f"{BASE}.clear_shopping_list", AsyncMock()),
    ):
        await run_command(hass, admin, {"id": 19, "action": "remove_recipe", "account": eid, "recipe_item": 500})
        await run_command(hass, admin, {"id": 20, "action": "clear", "account": eid, "version": version})
    with pytest.raises(HomeAssistantError):
        await run_command(hass, admin, {"id": 21, "action": "clear", "account": eid, "version": "wrong"})

    # shopping_add (lidl + local)
    hass.states.async_set("todo.bring_test", "0", {"supported_features": 69})
    todo_calls: list[tuple[str, dict]] = []

    async def _fake_todo(call):
        todo_calls.append((call.service, dict(call.data)))
        if call.service == "get_items":
            return {"todo.bring_test": {"items": []}}
        return {}

    hass.services.async_register("todo", "get_items", _fake_todo, supports_response=True)
    hass.services.async_register("todo", "add_item", _fake_todo)
    hass.services.async_register("todo", "update_item", _fake_todo)
    with (
        patch(f"{BASE}.get_recipe", AsyncMock(return_value=_stored_own(77))),
        patch(f"{BASE}.add_shopping_recipe", AsyncMock()),
    ):
        await run_command(hass, admin, {
            "id": 22, "action": "shopping_add", "account": eid,
            "recipe_ids": [77], "targets": ["local", "lidl"], "target": "todo.bring_test",
        })
        assert admin.results[-1][1]["local"]["added"] >= 1
        assert admin.results[-1][1]["lidl"]["added"] == 1

    # language_check
    with (
        patch(f"{BASE}.list_own_recipes", AsyncMock(return_value={"total": 2, "recipes": []})),
        patch(f"{BASE}.get_shopping_list", AsyncMock(return_value={"shoppingListRecipes": []})),
        patch(f"{BASE}.get_weekly_planner", AsyncMock(return_value={"weeklyPlanner": [{"id": 1}]})),
    ):
        await run_command(hass, admin, {"id": 23, "action": "language_check", "account": eid})
        assert set(admin.results[-1][1]) == {"en-US", "de-DE", "ro-RO"}

    # preview + save + recover
    from homeassistant.core import SupportsResponse

    async def _fake_send(call):
        return {"title": "T", "preview": "P", "recipe": {"name": "T"}, "recipe_id": 88}

    hass.services.async_register(DOMAIN, "send_recipe", _fake_send, supports_response=SupportsResponse.OPTIONAL)
    await run_command(hass, admin, {"id": 24, "action": "preview", "account": eid, "recipe": {"name": "T"}})
    tok = admin.results[-1][1]["token"]
    await run_command(hass, admin, {"id": 25, "action": "save", "account": eid, "token": tok, "private": True})
    assert admin.results[-1][1]["recipe_id"] == 88
    with pytest.raises(HomeAssistantError):
        await run_command(hass, admin, {"id": 26, "action": "recover", "account": eid, "token": "bad"})
    with pytest.raises(HomeAssistantError):
        await run_command(hass, admin, {"id": 27, "action": "save", "account": eid, "token": "expired"})
    with pytest.raises(Unauthorized):
        await run_command(hass, ro, {"id": 28, "action": "save", "account": eid, "token": "x"})
    with pytest.raises(Unauthorized):
        await run_command(hass, ro, {"id": 29, "action": "language_check", "account": eid})
    with pytest.raises(Unauthorized):
        await run_command(hass, ro, {"id": 30, "action": "recipe_get", "account": eid, "recipe_id": 7})
    with pytest.raises(Unauthorized):
        await run_command(hass, ro, {"id": 31, "action": "cover", "account": eid, "recipe_id": 7})
    with pytest.raises(Unauthorized):
        await run_command(hass, ro, {"id": 32, "action": "list_create", "account": eid, "name": "Nope"})

    # shopping_add compact style + skip_staples + lidl full (20510)
    hass.config_entries.async_update_entry(config_entry, options={"list_style": "products", "skip_staples": True})
    with (
        patch(f"{BASE}.get_recipe", AsyncMock(return_value=_stored_own(78))),
        patch(f"{BASE}.add_shopping_recipe", AsyncMock(side_effect=McApiError(400, code=20510, message="full"))),
    ):
        await run_command(hass, admin, {
            "id": 33, "action": "shopping_add", "account": eid,
            "recipe_ids": [78], "targets": ["local", "lidl"], "target": "todo.bring_test",
        })
        assert admin.results[-1][1]["lidl"]["error"] == "shopping_full"

    # recipe_services actions (get_recipe, save_recipe, delete_recipe, repair_recipe, add_to_shopping_list)
    with (
        patch(f"{BASE}.get_own_recipe", AsyncMock(return_value=_stored_own(7))),
        patch(f"{BASE}.get_recipe", AsyncMock(return_value=_stored_own(7))),
        patch(f"{BASE}.upload_cover", AsyncMock(return_value="m4")),
        patch(f"{BASE}.update_recipe", AsyncMock()),
        patch(f"{BASE}.trash_recipe", AsyncMock()),
        patch(f"{BASE}.create_recipe", AsyncMock(return_value={"id": 70})),
    ):
        g1 = await hass.services.async_call(DOMAIN, "get_recipe", {"recipe_id": 7}, blocking=True, return_response=True)
        assert g1["title"] == "Tomatensuppe"
        g2 = await hass.services.async_call(DOMAIN, "get_recipe", {"recipe_id": 7, "catalog": True}, blocking=True, return_response=True)
        assert g2["title"] == "Tomatensuppe"
        s1 = await hass.services.async_call(DOMAIN, "save_recipe", {"recipe": _sample_recipe_dict(), "private": False}, blocking=True, return_response=True)
        assert s1["recipe_id"] == 70
        r1 = await hass.services.async_call(DOMAIN, "repair_recipe", {"recipe_id": 7}, blocking=True, return_response=True)
        assert r1["status"] == "private-publish"
        d1 = await hass.services.async_call(DOMAIN, "delete_recipe", {"recipe_id": 7}, blocking=True, return_response=True)
        assert d1 == {"deleted": 7}
        a1 = await hass.services.async_call(DOMAIN, "add_to_shopping_list", {"recipe_ids": [78], "targets": ["local"], "target": "todo.bring_test"}, blocking=True, return_response=True)
        assert "local" in a1
