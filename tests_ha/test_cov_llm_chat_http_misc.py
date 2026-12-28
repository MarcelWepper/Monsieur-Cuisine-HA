"""Coverage tests for llm_api.py, http.py, smart_setup.py, chat.py, skills.py, cover_image.py, cooking_panel.py."""
from __future__ import annotations

import base64
import io
import json
from datetime import date, timedelta
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch

import aiohttp
from PIL import Image
import pytest
from homeassistant.core import Context, HomeAssistant
from homeassistant.data_entry_flow import FlowResultType
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import llm
from homeassistant.setup import async_setup_component

from custom_components.monsieur_cuisine_cloud.chat import MAX_CHATS, chat_command, history_prompt
from custom_components.monsieur_cuisine_cloud.const import (
    CONF_SHOPPING_LIST,
    DATA_FLOW_STARTS,
    DATA_FLOW_TOKENS,
    DOMAIN,
)
from custom_components.monsieur_cuisine_cloud.cover_image import render_cover
from custom_components.monsieur_cuisine_cloud.http import McCallbackView, McStartView
from custom_components.monsieur_cuisine_cloud.mcbridge.client import McApiError
from custom_components.monsieur_cuisine_cloud.skills import MAX_SKILL_BYTES, SKILLS_DIR, delete_skill, list_skills, read_skill, save_skill

BASE = "custom_components.monsieur_cuisine_cloud.mcbridge.client.McClient"


def _ctx() -> llm.LLMContext:
    return llm.LLMContext(platform="test", context=Context(), language="de", assistant="conversation", device_id=None)


async def _setup(hass: HomeAssistant, config_entry) -> None:
    assert await async_setup_component(hass, "http", {})
    config_entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(config_entry.entry_id)
    await hass.async_block_till_done()


async def test_all_llm_tools_invocation(hass: HomeAssistant, config_entry, mock_cloud) -> None:
    await _setup(hass, config_entry)
    eid = config_entry.entry_id
    hass.states.async_set("todo.bring_kuche", "0", {"friendly_name": "Küche", "supported_features": 69})
    hass.config_entries.async_update_entry(config_entry, options={**config_entry.options, CONF_SHOPPING_LIST: "todo.bring_kuche"})

    async def _todo(call):
        if call.service == "get_items":
            return {"todo.bring_kuche": {"items": [{"summary": "Milch", "description": "1 l"}]}}
        return {}

    hass.services.async_register("todo", "get_items", _todo, supports_response=True)
    hass.services.async_register("todo", "add_item", _todo)
    hass.services.async_register("todo", "update_item", _todo)

    api_id = f"{DOMAIN}-{eid}"
    instance = await llm.async_get_api(hass, api_id, _ctx())
    tools = {t.name: t for t in instance.tools}

    stored = {
        "id": 7, "title": "Suppe", "language": "de-DE", "status": "private-publish",
        "complexity": {"id": 99}, "categories": [],
        "servingSizes": [{"id": 1, "amount": 4, "servingUnit": "Portionen", "preparationTime": 5, "readyInTime": 15,
                          "ingredientGroups": [{"name": "Zutaten", "ingredients": [{"name": "Wasser", "amount": "500", "unit": "g"}]}],
                          "steps": [{"title": "S1", "description": "Kochen", "mode": {}}]}],
    }
    recipe_payload = json.dumps({
        "title": "Suppe", "description": "", "servings": 4, "serving_unit": "Portionen",
        "preparation_min": 5, "ready_in_min": 15,
        "groups": [{"name": "Zutaten", "ingredients": [{"name": "Wasser", "amount": "500", "unit": "g"}]}],
        "steps": [{"title": "S1", "description": "Kochen", "setting": None}],
    })
    with (
        patch(f"{BASE}.get_own_recipe", AsyncMock(return_value=stored)),
        patch(f"{BASE}.get_recipe", AsyncMock(return_value=stored)),
        patch(f"{BASE}.create_recipe", AsyncMock(return_value={"id": 8})),
        patch(f"{BASE}.upload_cover", AsyncMock(return_value="m1")),
        patch(f"{BASE}.update_recipe", AsyncMock()),
        patch(f"{BASE}.trash_recipe", AsyncMock()),
        patch(f"{BASE}.plan_recipe", AsyncMock()),
        patch(f"{BASE}.change_planned", AsyncMock()),
        patch(f"{BASE}.list_custom_lists", AsyncMock(return_value=[{"id": 10, "name": "Mittag", "recipeCount": 1}])),
        patch(f"{BASE}.list_recipes_in_list", AsyncMock(return_value={"bookmarks": [], "total": 0, "totalPage": 1})),
        patch(f"{BASE}.add_recipes_to_list", AsyncMock()),
        patch("custom_components.monsieur_cuisine_cloud._open_recipe", AsyncMock(return_value={"recipe_id": 7, "status": "sent"})),
    ):
        assert (await tools["get_recipe"].async_call(hass, llm.ToolInput("get_recipe", {"recipe_id": 7}), _ctx()))["title"] == "Suppe"
        assert (await tools["save_recipe"].async_call(hass, llm.ToolInput("save_recipe", {"recipe_json": recipe_payload}), _ctx()))["recipe_id"] == 8
        not_obj = await tools["save_recipe"].async_call(hass, llm.ToolInput("save_recipe", {"recipe_json": "[1,2]"}), _ctx())
        assert not_obj.error
        asked = await tools["delete_recipe"].async_call(hass, llm.ToolInput("delete_recipe", {"recipe_id": 7}), _ctx())
        assert asked["confirmation_required"] is True  # H014: nothing is deleted by the first call
        confirmed = {"recipe_id": 7, "confirmation": asked["confirmation"]}
        assert (await tools["delete_recipe"].async_call(hass, llm.ToolInput("delete_recipe", confirmed), _ctx()))["deleted"] == 7
        shop = await tools["get_shopping_list"].async_call(hass, llm.ToolInput("get_shopping_list", {}), _ctx())
        assert shop["shopping_list"][0]["item"] == "Milch"
        added = await tools["add_to_shopping_list"].async_call(hass, llm.ToolInput("add_to_shopping_list", {"recipe_ids": [7]}), _ctx())
        assert "local" in added
        plan = await tools["get_weekly_planner"].async_call(hass, llm.ToolInput("get_weekly_planner", {}), _ctx())
        assert "entries" in plan
        assert (await tools["add_to_planner"].async_call(hass, llm.ToolInput("add_to_planner", {"recipe_id": 7, "date": (date.today() + timedelta(days=1)).isoformat()}), _ctx()))["done"] is True
        assert (await tools["move_planned"].async_call(hass, llm.ToolInput("move_planned", {"entry_id": 1, "date": (date.today() + timedelta(days=2)).isoformat()}), _ctx()))["done"] is True
        asked = await tools["remove_planned"].async_call(hass, llm.ToolInput("remove_planned", {"entry_id": 1}), _ctx())
        assert asked["confirmation_required"] is True
        confirmed = {"entry_id": 1, "confirmation": asked["confirmation"]}
        assert (await tools["remove_planned"].async_call(hass, llm.ToolInput("remove_planned", confirmed), _ctx()))["done"] is True
        status = await tools["get_cooking_status"].async_call(hass, llm.ToolInput("get_cooking_status", {}), _ctx())
        assert "machines" in status
        opened = await tools["open_recipe_on_smart"].async_call(hass, llm.ToolInput("open_recipe_on_smart", {"recipe_id": 7}), _ctx())
        assert opened["recipe_id"] == 7
        fav_all = await tools["get_favourites"].async_call(hass, llm.ToolInput("get_favourites", {}), _ctx())
        assert "lists" in fav_all
        fav_one = await tools["get_favourites"].async_call(hass, llm.ToolInput("get_favourites", {"list_id": 0}), _ctx())
        assert "recipes" in fav_one
        await tools["add_to_favourites"].async_call(hass, llm.ToolInput("add_to_favourites", {"recipe_id": 7, "list_id": 0}), _ctx())


async def test_http_callback_and_start_views(hass: HomeAssistant) -> None:
    def _req(query: dict[str, str], headers: dict[str, str] | None = None):
        return SimpleNamespace(app={"hass": hass}, query=query, headers=headers or {"Accept-Language": "de-DE"})

    cb = McCallbackView()
    assert (await cb.get(_req({}))).status == 400
    assert (await cb.get(_req({"state": "not-base64"}))).status == 400

    bad_state = base64.urlsafe_b64encode(json.dumps({"fid": 123, "s": ""}).encode()).decode().rstrip("=")
    assert (await cb.get(_req({"state": bad_state}))).status == 400

    good_state = base64.urlsafe_b64encode(json.dumps({"fid": "f1", "s": "tok"}).encode()).decode().rstrip("=")
    assert (await cb.get(_req({"state": good_state}))).status == 400

    hass.data.setdefault(DOMAIN, {})[DATA_FLOW_TOKENS] = {"f1": ("tok", "de")}
    assert (await cb.get(_req({"state": good_state}))).status == 400  # missing code

    with patch.object(hass.config_entries.flow, "async_configure", AsyncMock(return_value={"type": FlowResultType.CREATE_ENTRY})):
        assert (await cb.get(_req({"state": good_state, "code": "abc"}))).status == 200
    with patch.object(hass.config_entries.flow, "async_configure", AsyncMock(side_effect=RuntimeError("boom"))):
        assert (await cb.get(_req({"state": good_state, "code": "abc"}))).status == 400

    start = McStartView()
    assert (await start.get(_req({}))).status == 400
    hass.data[DOMAIN][DATA_FLOW_STARTS] = {"f1": "https://lidl.example/auth"}
    resp_desktop = await start.get(_req({"flow": "f1", "s": "tok"}, {"User-Agent": "Mozilla/5.0 Chrome/130"}))
    assert resp_desktop.status in (200, 302)
    resp_ios = await start.get(_req({"flow": "f1", "s": "tok"}, {"User-Agent": "iPhone"}))
    assert resp_ios.status == 200


async def test_smart_setup_options_pair_and_wake(hass: HomeAssistant, config_entry, mock_cloud) -> None:
    await _setup(hass, config_entry)
    flow = await hass.config_entries.options.async_init(config_entry.entry_id)
    assert flow["type"] is FlowResultType.MENU

    # pair step: invalid qr -> rejected -> unconfirmed -> success
    form = await hass.config_entries.options.async_configure(flow["flow_id"], {"next_step_id": "pair"})
    assert form["type"] is FlowResultType.FORM
    bad = await hass.config_entries.options.async_configure(form["flow_id"], {"smart_pairing_qr": "not-json"})
    assert bad["errors"]["base"] == "invalid_qr"

    valid_qr = json.dumps({
        "deviceID": "smart-1",
        "aesKey": base64.b64encode(b"0123456789abcdef").decode(),
        "iv": base64.b64encode(b"abcdef0123456789").decode(),
        "cipherText": "opaque-record",
    })
    with patch(f"{BASE}.pair_smart", AsyncMock(side_effect=McApiError(400, message="no"))):
        rej = await hass.config_entries.options.async_configure(form["flow_id"], {"smart_pairing_qr": valid_qr})
        assert rej["errors"]["base"] == "pair_rejected"
    with patch(f"{BASE}.pair_smart", AsyncMock(side_effect=aiohttp.ClientError("net"))):
        unc = await hass.config_entries.options.async_configure(form["flow_id"], {"smart_pairing_qr": valid_qr})
        assert unc["errors"]["base"] == "pair_unconfirmed"
    with patch(f"{BASE}.pair_smart", AsyncMock(return_value="cred-1")):
        ok = await hass.config_entries.options.async_configure(form["flow_id"], {"smart_pairing_qr": valid_qr})
        assert ok["type"] is FlowResultType.CREATE_ENTRY

    # wake step
    flow2 = await hass.config_entries.options.async_init(config_entry.entry_id)
    form2 = await hass.config_entries.options.async_configure(flow2["flow_id"], {"next_step_id": "wake"})
    ok2 = await hass.config_entries.options.async_configure(form2["flow_id"], {"wake_smart": False})
    assert ok2["type"] is FlowResultType.CREATE_ENTRY


async def test_chat_skills_and_cover_image_edges(hass: HomeAssistant, clean_skills: None) -> None:
    # chat.py edge cases
    assert history_prompt([]) is None
    big = [{"role": "user", "text": "x" * 2000} for _ in range(5)]
    assert history_prompt(big) is not None

    user = SimpleNamespace(id="u1")
    with pytest.raises(HomeAssistantError):
        await chat_command(hass, None, Context(), {"action": "chats"})
    with pytest.raises(HomeAssistantError):
        await chat_command(hass, user, Context(), {"action": "chat_get", "chat_id": "missing"})
    with pytest.raises(HomeAssistantError):
        await chat_command(hass, user, Context(), {"action": "chat_rename", "chat_id": "missing", "name": "X"})
    with pytest.raises(HomeAssistantError):
        await chat_command(hass, user, Context(), {"action": "chat_send", "text": "   "})
    with pytest.raises(HomeAssistantError):
        await chat_command(hass, user, Context(), {"action": "chat_send", "chat_id": "missing", "text": "Hi"})
    with patch("custom_components.monsieur_cuisine_cloud.chat._converse", AsyncMock(side_effect=ValueError("bad agent"))):
        with pytest.raises(HomeAssistantError):
            await chat_command(hass, user, Context(), {"action": "chat_send", "text": "Hi", "agent_id": "bad"})

    # skills.py edge cases
    assert await read_skill(hass, "nonexistent") is None
    assert await delete_skill(hass, "nonexistent") is False
    with pytest.raises(ValueError):
        await save_skill(hass, "oversized", "x" * (MAX_SKILL_BYTES + 10))
    root = Path(hass.config.path(SKILLS_DIR))
    root.mkdir(parents=True, exist_ok=True)
    (root / "too-big.md").write_bytes(b"a" * (MAX_SKILL_BYTES + 10))
    with pytest.raises(ValueError):
        await read_skill(hass, "too-big")
    assert all(s["slug"] != "too-big" for s in await list_skills(hass))

    # cover_image.py edge cases (portrait crop + RGBA conversion)
    buf = io.BytesIO()
    Image.new("RGBA", (200, 600), (10, 20, 30, 128)).save(buf, format="PNG")
    out = render_cover(buf.getvalue())
    assert "details" in out and "thumbnail" in out
    with pytest.raises(ValueError):
        render_cover(b"not an image")
