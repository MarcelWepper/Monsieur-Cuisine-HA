"""HA harness tests for pantry/leftover matching, missing-item shopping add, LLM tool, and photo recipe scan."""
from __future__ import annotations

import base64
import io
import json
from enum import IntFlag
import sys
import types
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

from PIL import Image
import pytest

from homeassistant.auth.permissions import PolicyPermissions
from homeassistant.core import Context, HomeAssistant
from homeassistant.exceptions import HomeAssistantError, Unauthorized
from homeassistant.helpers import llm
from homeassistant.setup import async_setup_component
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.monsieur_cuisine_cloud.const import (
    ATTR_CONFIG_ENTRY_ID,
    CONF_COMPANION_APP_ID,
    CONF_JWT,
    CONF_LIST_STYLE,
    CONF_SHOPPING_LIST,
    CONF_USER_ID,
    DOMAIN,
    LIVE_MODEL,
)
from custom_components.monsieur_cuisine_cloud.llm_api import FindRecipesByIngredients, _tools_for
from custom_components.monsieur_cuisine_cloud.mcbridge.client import McApiError
from custom_components.monsieur_cuisine_cloud.mcbridge.pantry import (
    extract_ingredients,
    match_recipes,
    normalize_ingredient,
    parse_have,
)
from custom_components.monsieur_cuisine_cloud.pantry_index import (
    _parse_ai_recipe,
    _prepare_scan_jpeg,
    extract_recipe_from_photo,
)
from custom_components.monsieur_cuisine_cloud.recipe_panel import run_command

BASE = "custom_components.monsieur_cuisine_cloud.mcbridge.client.McClient"


def _make_entry(hass: HomeAssistant, *, options: dict | None = None) -> MockConfigEntry:
    entry = MockConfigEntry(
        domain=DOMAIN,
        title="Test Account",
        unique_id="user-pantry-1",
        data={CONF_JWT: "fake-jwt", CONF_COMPANION_APP_ID: "comp-1", CONF_USER_ID: 42},
        options=options or {},
    )
    entry.add_to_hass(hass)
    return entry


async def _setup(hass: HomeAssistant, entry: MockConfigEntry) -> None:
    assert await async_setup_component(hass, "http", {})
    with (
        patch(f"{BASE}.get_devices", AsyncMock(return_value=[{"id": "smart-1", "modelName": LIVE_MODEL, "iotConnectionStatus": "CONNECT"}])),
        patch(f"{BASE}.list_own_recipes", AsyncMock(return_value={"total": 0, "recipes": []})),
        patch(f"{BASE}.get_shopping_list", AsyncMock(return_value={"shoppingListRecipes": [], "shoppingListCustomItems": []})),
        patch(f"{BASE}.get_weekly_planner", AsyncMock(return_value={"weeklyPlanner": []})),
        patch("custom_components.monsieur_cuisine_cloud.coordinator.McLiveCoordinator.async_start"),
    ):
        assert await hass.config_entries.async_setup(entry.entry_id)
        await hass.async_block_till_done()


def _conn(user: SimpleNamespace) -> SimpleNamespace:
    out: list[object] = []
    return SimpleNamespace(
        user=user,
        context=lambda _msg: Context(user_id=user.id),
        send_result=lambda _mid, res: out.append(res),
        results=out,
    )


def _sample_png_b64(mode: str = "RGB") -> str:
    buf = io.BytesIO()
    color = (180, 90, 50, 200) if mode == "RGBA" else (180, 90, 50)
    Image.new(mode, (320, 240), color).save(buf, format="PNG")
    return "data:image/png;base64," + base64.b64encode(buf.getvalue()).decode("ascii")


def test_pantry_pure_matching_and_normalization() -> None:
    assert normalize_ingredient("Frische Tomaten (gewürfelt)") == "tomat"
    assert parse_have("Spinat, Feta;\nTomaten, Spinat") == ["spinat", "feta", "tomat"]
    assert parse_have(["Spinat, Feta", "Zwiebeln"]) == ["spinat", "feta", "zwiebel"]

    rec1 = {
        "id": 1, "name": "Spinat-Feta-Orzo",
        "servingSizes": [{"id": 1, "ingredients": [
            {"name": "Babyspinat", "amount": "200", "unit": "g"},
            {"name": "Feta", "amount": "200", "unit": "g"},
            {"name": "Orzo", "amount": "250", "unit": "g"},
            {"name": "Salz", "amount": "1", "unit": "TL"},
        ]}],
    }
    rec2 = {
        "id": 2, "name": "Spinat-Omelett",
        "servingSizes": [{"id": 1, "ingredients": [
            {"name": "Spinat", "amount": "100", "unit": "g"},
            {"name": "Feta", "amount": "50", "unit": "g"},
        ]}],
    }
    indexed = [
        {"id": 1, "title": "Spinat-Feta-Orzo", "ingredients": extract_ingredients(rec1)},
        {"id": 2, "title": "Spinat-Omelett", "ingredients": extract_ingredients(rec2)},
        {"id": 3, "title": "Leer", "ingredients": []},
    ]
    assert match_recipes(indexed, []) == []
    matches = match_recipes(indexed, parse_have("Spinat, Feta"), max_missing=2)
    assert [m["id"] for m in matches] == [2, 1]
    assert matches[0]["missing"] == []
    assert [m["name"] for m in matches[1]["missing"]] == ["Orzo"]


async def test_pantry_panel_service_llm_and_missing_shopping_add(hass: HomeAssistant) -> None:
    entry = _make_entry(hass, options={CONF_SHOPPING_LIST: "todo.bring", CONF_LIST_STYLE: "products"})
    await _setup(hass, entry)

    admin = SimpleNamespace(id="u-adm", name="Admin", is_admin=True, permissions=PolicyPermissions({}, None))
    non_admin = SimpleNamespace(id="u-usr", name="User", is_admin=False, permissions=PolicyPermissions({}, None))

    own_list = {"total": 1, "recipes": [{"id": 10, "name": "Spinat-Feta-Orzo", "lastUpdated": "2026-12-12"}]}
    fav_list = [{"id": 20, "name": "Tomatensuppe", "lastUpdated": "2026-12-12"}]
    own_detail = {
        "id": 10, "name": "Spinat-Feta-Orzo",
        "servingSizes": [{"id": 1, "ingredients": [
            {"name": "Babyspinat", "amount": "200", "unit": "g"},
            {"name": "Feta", "amount": "200", "unit": "g"},
            {"name": "Orzo", "amount": "250", "unit": "g"},
        ]}],
    }
    fav_detail = {
        "id": 20, "name": "Tomatensuppe",
        "servingSizes": [{"id": 1, "ingredients": [{"name": "Tomaten", "amount": "500", "unit": "g"}]}],
    }

    with (
        patch(f"{BASE}.list_own_recipes", AsyncMock(return_value=own_list)),
        patch(f"{BASE}.favorite_recipes", AsyncMock(return_value=fav_list)),
        patch(f"{BASE}.get_own_recipe", AsyncMock(return_value=own_detail)) as own_mock,
        patch(f"{BASE}.get_recipe", AsyncMock(return_value=fav_detail)),
    ):
        # First call populates cache
        res = await hass.services.async_call(
            DOMAIN, "find_recipes_by_ingredients",
            {ATTR_CONFIG_ENTRY_ID: entry.entry_id, "ingredients": "Spinat, Feta", "max_missing": 2},
            blocking=True, return_response=True,
        )
        assert len(res["matches"]) == 1
        assert res["matches"][0]["id"] == 10
        assert own_mock.call_count == 1

        # Second call hits cache (no re-fetch), also exercises pruning when fav disappears
        with patch(f"{BASE}.favorite_recipes", AsyncMock(side_effect=McApiError(500, 1, "fav down"))):
            res2 = await hass.services.async_call(
                DOMAIN, "find_recipes_by_ingredients",
                {ATTR_CONFIG_ENTRY_ID: entry.entry_id, "ingredients": "Spinat"},
                blocking=True, return_response=True,
            )
            assert len(res2["matches"]) == 1
            assert own_mock.call_count == 1

        # Multi-page own recipes + _fetch_recipe_detail error path
        with (
            patch(f"{BASE}.list_own_recipes", AsyncMock(side_effect=[
                {"total": 35, "recipes": [{"id": 10, "name": "Spinat-Feta-Orzo", "lastUpdated": "2026-12-12"}]},
                {"total": 35, "recipes": [{"id": 30, "name": "Spinat-Salat", "lastUpdated": "2026-12-12"}]},
            ])),
            patch(f"{BASE}.get_own_recipe", AsyncMock(side_effect=McApiError(404, 1, "gone"))),
        ):
            res3 = await hass.services.async_call(
                DOMAIN, "find_recipes_by_ingredients",
                {ATTR_CONFIG_ENTRY_ID: entry.entry_id, "ingredients": "Spinat"},
                blocking=True, return_response=True,
            )
            assert res3["indexed"] >= 1

        # LLM tool in read tier
        assert FindRecipesByIngredients in _tools_for("read")
        tool = FindRecipesByIngredients(entry.entry_id)
        ctx = llm.LLMContext(platform="test", context=Context(), language="de", assistant="conversation", device_id=None)
        llm_res = await tool.run(hass, ctx, {"ingredients": "Spinat, Feta"})
        assert llm_res["matches"][0]["id"] == 10

    # Empty ingredients -> empty result
    c = _conn(admin)
    await run_command(hass, c, {"id": 1, "action": "pantry_match", "account": entry.entry_id, "have": ""})
    assert c.results[-1]["matches"] == []

    # Cloud error on list_own_recipes
    with patch(f"{BASE}.list_own_recipes", AsyncMock(side_effect=McApiError(500, 1, "down"))):
        with pytest.raises(HomeAssistantError):
            await run_command(hass, _conn(admin), {"id": 2, "action": "pantry_match", "account": entry.entry_id, "have": "Spinat"})

    # pantry_add_missing: valid compact + valid lines + unauthorized + invalid target + empty missing
    hass.states.async_set("todo.bring", "0", {"supported_features": 69})
    hass.services.async_register("todo", "get_items", AsyncMock(return_value={"todo.bring": {"items": []}}), supports_response=True)
    add_mock = AsyncMock()
    hass.services.async_register("todo", "add_item", add_mock)
    hass.services.async_register("todo", "update_item", AsyncMock())

    await run_command(hass, c, {
        "id": 3, "action": "pantry_add_missing", "account": entry.entry_id,
        "recipe_id": 10, "recipe_title": "Spinat-Feta-Orzo",
        "missing": [{"name": "Orzo", "amount": "250", "unit": "g"}],
    })
    assert c.results[-1]["added"] == 1 and add_mock.called

    with pytest.raises(Unauthorized):
        await run_command(hass, _conn(non_admin), {
            "id": 4, "action": "pantry_add_missing", "account": entry.entry_id,
            "missing": [{"name": "Orzo"}],
        })
    with pytest.raises(HomeAssistantError):
        await run_command(hass, _conn(admin), {
            "id": 5, "action": "pantry_add_missing", "account": entry.entry_id,
            "target": "todo.nonexistent", "missing": [{"name": "Orzo"}],
        })
    with pytest.raises(HomeAssistantError):
        await run_command(hass, _conn(admin), {
            "id": 6, "action": "pantry_add_missing", "account": entry.entry_id,
            "missing": [{"name": "   "}],
        })


async def test_photo_recipe_scan_and_error_paths(hass: HomeAssistant) -> None:
    entry = _make_entry(hass)
    await _setup(hass, entry)
    admin = SimpleNamespace(id="u-adm", name="Admin", is_admin=True, permissions=PolicyPermissions({}, None))
    non_admin = SimpleNamespace(id="u-usr", name="User", is_admin=False, permissions=PolicyPermissions({}, None))

    # Helpers
    assert _prepare_scan_jpeg(_sample_png_b64("RGBA")).startswith(b"\xff\xd8")
    with pytest.raises(ValueError):
        _prepare_scan_jpeg("")
    with pytest.raises(ValueError):
        _prepare_scan_jpeg("!!!bad!!!")
    with pytest.raises(ValueError):
        _prepare_scan_jpeg(base64.b64encode(b"not-an-image").decode())

    assert _parse_ai_recipe({"title": "A"}) == {"title": "A"}
    assert _parse_ai_recipe('```json\n{"title": "B"}\n```') == {"title": "B"}
    with pytest.raises(ValueError):
        _parse_ai_recipe("not json")

    # Unauthorized non-admin
    with pytest.raises(Unauthorized):
        await run_command(hass, _conn(non_admin), {
            "id": 1, "action": "recipe_from_photo", "account": entry.entry_id, "image": _sample_png_b64(),
        })

    # Stub ai_task + conversation modules so tests work even when hassil is not installed
    class _Feat(IntFlag):
        GENERATE_DATA = 1
        SUPPORT_ATTACHMENTS = 2

    data_comp = "ai_task_comp"
    data_prefs = "ai_task_prefs"
    fake_const = types.ModuleType("homeassistant.components.ai_task.const")
    fake_const.AITaskEntityFeature = _Feat  # type: ignore[attr-defined]
    fake_const.DATA_COMPONENT = data_comp  # type: ignore[attr-defined]
    fake_const.DATA_PREFERENCES = data_prefs  # type: ignore[attr-defined]
    fake_ai_task = types.ModuleType("homeassistant.components.ai_task")
    fake_ai_task.GenDataTask = lambda **kw: SimpleNamespace(**kw)  # type: ignore[attr-defined]
    fake_ai_task.const = fake_const  # type: ignore[attr-defined]
    fake_conv = types.ModuleType("homeassistant.components.conversation")
    fake_conv.Attachment = lambda **kw: SimpleNamespace(**kw)  # type: ignore[attr-defined]

    with patch.dict(sys.modules, {
        "homeassistant.components.ai_task": fake_ai_task,
        "homeassistant.components.ai_task.const": fake_const,
        "homeassistant.components.conversation": fake_conv,
    }):
        # No AI Task configured
        with pytest.raises(HomeAssistantError):
            await extract_recipe_from_photo(hass, Context(), _sample_png_b64(), language="de-DE")

        # AI Task without vision support
        no_vision = SimpleNamespace(supported_features=_Feat.GENERATE_DATA)
        hass.data[data_prefs] = SimpleNamespace(gen_data_entity_id="ai_task.test")
        hass.data[data_comp] = SimpleNamespace(get_entity=lambda _eid: no_vision)
        with pytest.raises(HomeAssistantError):
            await extract_recipe_from_photo(hass, Context(), _sample_png_b64(), language="de-DE")

        # Happy path via recipe_panel action
        ai_json = json.dumps({
            "title": "Omas Tomatensuppe",
            "description": "Schnell und cremig",
            "servings": 4,
            "preparation_min": 10,
            "ready_in_min": 25,
            "ingredients": ["500 g Tomaten", "1 Zwiebel", "200 ml Sahne"],
            "steps": ["Zwiebel 5 Sek./Stufe 5 zerkleinern.", "Tomaten 15 Min./100 °C/Stufe 1 kochen."],
        })
        vision_entity = SimpleNamespace(
            supported_features=_Feat.GENERATE_DATA | _Feat.SUPPORT_ATTACHMENTS,
            internal_async_generate_data=AsyncMock(return_value=SimpleNamespace(data=ai_json)),
        )
        hass.data[data_comp] = SimpleNamespace(get_entity=lambda _eid: vision_entity)

        c = _conn(admin)
        await run_command(hass, c, {
            "id": 2, "action": "recipe_from_photo", "account": entry.entry_id,
            "image": _sample_png_b64(), "language": "de-DE",
        })
        scanned = c.results[-1]
        assert scanned["recipe"]["title"] == "Omas Tomatensuppe"
        assert len(scanned["recipe"]["groups"][0]["ingredients"]) == 3
        assert len(scanned["recipe"]["steps"]) >= 2

        # Empty AI output raises photo_scan_failed
        vision_empty = SimpleNamespace(
            supported_features=_Feat.GENERATE_DATA | _Feat.SUPPORT_ATTACHMENTS,
            internal_async_generate_data=AsyncMock(return_value=SimpleNamespace(data={"title": "Leer", "ingredients": [], "steps": []})),
        )
        hass.data[data_comp] = SimpleNamespace(get_entity=lambda _eid: vision_empty)
        with pytest.raises(HomeAssistantError):
            await extract_recipe_from_photo(hass, Context(), _sample_png_b64(), language="en-US")


async def test_photo_scan_picks_a_vision_ai_task_when_no_preferred_entity_is_set(hass: HomeAssistant) -> None:
    """Without a preferred AI Task, the first entity that can read pictures is used, not just the first one."""

    class _Feat(IntFlag):
        GENERATE_DATA = 1
        SUPPORT_ATTACHMENTS = 2

    fake_const = types.ModuleType("homeassistant.components.ai_task.const")
    fake_const.AITaskEntityFeature = _Feat  # type: ignore[attr-defined]
    fake_const.DATA_COMPONENT = "ai_task_comp"  # type: ignore[attr-defined]
    fake_const.DATA_PREFERENCES = "ai_task_prefs"  # type: ignore[attr-defined]
    fake_ai_task = types.ModuleType("homeassistant.components.ai_task")
    fake_ai_task.GenDataTask = lambda **kw: SimpleNamespace(**kw)  # type: ignore[attr-defined]
    fake_ai_task.const = fake_const  # type: ignore[attr-defined]
    fake_conv = types.ModuleType("homeassistant.components.conversation")
    fake_conv.Attachment = lambda **kw: SimpleNamespace(**kw)  # type: ignore[attr-defined]

    answer = json.dumps({"title": "Fallback-Suppe", "ingredients": ["1 Zwiebel"], "steps": ["Zwiebel 5 Sek./Stufe 5 zerkleinern."]})
    text_only = SimpleNamespace(
        supported_features=_Feat.GENERATE_DATA,
        internal_async_generate_data=AsyncMock(side_effect=AssertionError("the text-only entity must not be used")),
    )
    vision = SimpleNamespace(
        supported_features=_Feat.GENERATE_DATA | _Feat.SUPPORT_ATTACHMENTS,
        internal_async_generate_data=AsyncMock(return_value=SimpleNamespace(data=answer)),
    )
    with patch.dict(sys.modules, {
        "homeassistant.components.ai_task": fake_ai_task,
        "homeassistant.components.ai_task.const": fake_const,
        "homeassistant.components.conversation": fake_conv,
    }):
        hass.data["ai_task_prefs"] = SimpleNamespace(gen_data_entity_id=None)
        hass.data["ai_task_comp"] = SimpleNamespace(get_entity=lambda _eid: None, entities=[text_only, vision])
        recipe = await extract_recipe_from_photo(hass, Context(), _sample_png_b64(), language="de-DE")
        assert recipe["recipe"]["title"] == "Fallback-Suppe"
        vision.internal_async_generate_data.assert_awaited_once()
        text_only.internal_async_generate_data.assert_not_awaited()

        hass.data["ai_task_comp"] = SimpleNamespace(get_entity=lambda _eid: None, entities=[text_only])
        with pytest.raises(HomeAssistantError):
            await extract_recipe_from_photo(hass, Context(), _sample_png_b64(), language="de-DE")
