"""Coverage tests for __init__.py, coordinator.py, sensor.py, todo.py, calendar.py, binary_sensor.py, diagnostics.py, pairing_issue.py, migration.py, wake.py."""
from __future__ import annotations

import asyncio
from datetime import datetime, timedelta, timezone
from unittest.mock import AsyncMock, MagicMock, patch

import aiohttp
import pytest
from homeassistant.components.todo import TodoItem, TodoItemStatus
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ConfigEntryAuthFailed, HomeAssistantError
from homeassistant.helpers import device_registry as dr, entity_registry as er, issue_registry as ir
from homeassistant.helpers.update_coordinator import UpdateFailed
from homeassistant.setup import async_setup_component
from homeassistant.util import dt as dt_util
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.monsieur_cuisine_cloud import (
    _recipe_summary,
    _service_reason,
    async_migrate_entry,
)
from custom_components.monsieur_cuisine_cloud.const import (
    CONF_ASLEEP_WATTS,
    CONF_SMART_PAIRINGS,
    CONF_WAKE,
    CONF_WAKE_SWITCH,
    DATA_LIVE,
    DOMAIN,
    LIVE_MODEL,
)
from custom_components.monsieur_cuisine_cloud.diagnostics import async_get_config_entry_diagnostics
from custom_components.monsieur_cuisine_cloud.mcbridge.client import McApiError, McAuthError
from custom_components.monsieur_cuisine_cloud.mcbridge.grpcstatus import DeviceStatus
from custom_components.monsieur_cuisine_cloud.pairing_issue import remove_pairing_issues, sync_pairing_issues
from custom_components.monsieur_cuisine_cloud.wake import asleep_watts, wake_if_asleep, wake_problem, wake_switch

BASE = "custom_components.monsieur_cuisine_cloud.mcbridge.client.McClient"


async def _setup(hass: HomeAssistant, config_entry: MockConfigEntry) -> None:
    assert await async_setup_component(hass, "http", {})
    config_entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(config_entry.entry_id)
    await hass.async_block_till_done()


def _schema_recipe() -> dict:
    return {
        "@type": "Recipe",
        "name": "Blitz-Suppe",
        "recipeYield": "4 Portionen",
        "prepTime": "PT10M",
        "totalTime": "PT25M",
        "recipeIngredient": ["500 g Tomaten", "1 TL Salz"],
        "recipeInstructions": [
            {"@type": "HowToStep", "name": "Kochen", "text": "10 Min. / 100 °C / Stufe 2"},
        ],
    }


async def test_init_services_lists_send_open_copy(hass: HomeAssistant, config_entry: MockConfigEntry, mock_cloud) -> None:
    # Add pairing data so open_recipe_on_smart can run
    paired = MockConfigEntry(
        domain=DOMAIN,
        title="Paired account",
        unique_id="user-1",
        version=2,
        data={
            **config_entry.data,
            CONF_SMART_PAIRINGS: {"smart-1": {"token": "tok-1", "companion_id": "companion-1"}},
        },
        options={CONF_WAKE: True, CONF_WAKE_SWITCH: "switch.mc_plug"},
    )
    await _setup(hass, paired)
    eid = paired.entry_id
    runtime = paired.runtime_data

    # Helpers
    assert _service_reason(McApiError(400, code=123, message="x")) == "HTTP 400, code 123"
    assert _service_reason(McApiError(500, message="x")) == "HTTP 500"
    summary = _recipe_summary({"translationId": 5, "recipe": {"id": 9, "name": "Suppe", "thumbnail": {"landscape": "https://x/1.jpg"}}, "listInfo": [{"name": "Fav"}]})
    assert summary["recipe_id"] == 9 and summary["lists"] == ["Fav"]

    # Diagnostics
    diag = await async_get_config_entry_diagnostics(hass, paired)
    assert diag["entry"]["data"]["jwt"] == "**REDACTED**"

    # Recipe list services
    with (
        patch(f"{BASE}.list_custom_lists", AsyncMock(return_value=[{"id": 10, "name": "Mittag", "recipeCount": 1}])),
        patch(f"{BASE}.create_custom_list", AsyncMock(return_value={"created_list": {"id": 11, "name": "Abend"}})),
        patch(f"{BASE}.rename_custom_list", AsyncMock()),
        patch(f"{BASE}.delete_custom_list", AsyncMock()),
        patch(f"{BASE}.list_recipes_in_list", AsyncMock(return_value={"bookmarks": [{"translationId": 5, "recipe": {"id": 9, "name": "Suppe"}}], "total": 1, "totalPage": 1})),
        patch(f"{BASE}.add_recipes_to_list", AsyncMock()),
        patch(f"{BASE}.remove_recipes_from_list", AsyncMock()),
    ):
        r = await hass.services.async_call(DOMAIN, "list_recipe_lists", {}, blocking=True, return_response=True)
        assert r["lists"][0]["id"] == 10
        r = await hass.services.async_call(DOMAIN, "create_recipe_list", {"name": "Abend"}, blocking=True, return_response=True)
        assert r["created_list"]["id"] == 11
        await hass.services.async_call(DOMAIN, "rename_recipe_list", {"list_id": 10, "name": "Neu"}, blocking=True)
        await hass.services.async_call(DOMAIN, "delete_recipe_list", {"list_id": 10}, blocking=True)
        r = await hass.services.async_call(DOMAIN, "list_recipes_in_list", {"list_id": 10}, blocking=True, return_response=True)
        assert r["recipes"][0]["recipe_id"] == 9
        await hass.services.async_call(DOMAIN, "add_recipes_to_list", {"list_id": 10, "translation_ids": [5]}, blocking=True)
        await hass.services.async_call(DOMAIN, "remove_recipes_from_list", {"list_id": 10, "translation_ids": [5]}, blocking=True)

    # send_recipe: dry_run, draft, private with auto-cover, url fetch
    with (
        patch(f"{BASE}.create_recipe", AsyncMock(return_value={"id": 88})),
        patch(f"{BASE}.get_own_recipe", AsyncMock(return_value={
            "id": 88, "title": "Blitz-Suppe", "status": "private-publish",
            "detailsImage": {"landscapeMedia": {"id": "img-1"}},
            "thumbnail": {"landscapeMedia": {"id": "img-1"}},
            "servingSizes": [{"id": 1, "ingredientGroups": [{"name": "Zutaten", "ingredients": [{"name": "Tomaten"}]}], "steps": [{"title": "Kochen"}]}],
        })),
        patch("custom_components.monsieur_cuisine_cloud.saved_as_reviewed", return_value=True),
        patch(f"{BASE}.upload_cover", AsyncMock(return_value="img-1")),
        patch(f"{BASE}.update_recipe", AsyncMock()),
    ):
        dry = await hass.services.async_call(DOMAIN, "send_recipe", {"recipe": _schema_recipe(), "dry_run": True}, blocking=True, return_response=True)
        assert dry["title"] == "Blitz-Suppe"
        draft = await hass.services.async_call(DOMAIN, "send_recipe", {"recipe": _schema_recipe(), "dry_run": False, "private": False}, blocking=True, return_response=True)
        assert draft["recipe_id"] == 88
        priv = await hass.services.async_call(DOMAIN, "send_recipe", {"recipe": _schema_recipe(), "dry_run": False, "private": True}, blocking=True, return_response=True)
        assert priv["recipe_id"] == 88 and priv["status"] == "private-publish"

    html = '<script type="application/ld+json">{"@type":"Recipe","name":"Web-Suppe","recipeIngredient":["100 g Wasser"],"recipeInstructions":["5 Min. / 100 °C / Stufe 1"]}</script>'
    with patch("custom_components.monsieur_cuisine_cloud.recipe_fetch.fetch_recipe_page", AsyncMock(return_value=html)):
        url_dry = await hass.services.async_call(DOMAIN, "send_recipe", {"url": "https://example.com/r", "dry_run": True}, blocking=True, return_response=True)
        assert url_dry["title"] == "Web-Suppe"

    # open_recipe_on_smart
    with (
        patch(f"{BASE}.get_recipe_for_display", AsyncMock(return_value={"id": 88, "name": "Blitz-Suppe", "status": "private-publish"})),
        patch.object(runtime[DATA_LIVE].recipe_requests, "ensure_connected", AsyncMock(return_value="connected")),
        patch(f"{BASE}.open_recipe", AsyncMock()),
    ):
        opened = await hass.services.async_call(DOMAIN, "open_recipe_on_smart", {"recipe_id": 88, "connect_if_needed": True}, blocking=True, return_response=True)
        assert opened["recipe_id"] == 88 and opened["connection"] == "confirmed"

    # open_recipe_on_smart failure branches
    runtime[DATA_LIVE].recipe_requests.close()
    with (
        patch(f"{BASE}.get_recipe_for_display", AsyncMock(return_value={"id": 88, "name": "Blitz-Suppe"})),
        patch.object(runtime[DATA_LIVE].recipe_requests, "ensure_connected", AsyncMock(return_value="connected")),
        patch(f"{BASE}.open_recipe", AsyncMock(side_effect=McApiError(401, code=1, message="nope"))),
    ):
        with pytest.raises(HomeAssistantError):
            await hass.services.async_call(DOMAIN, "open_recipe_on_smart", {"recipe_id": 88}, blocking=True)

    # copy_shopping_list
    hass.states.async_set("todo.local_list", "0", {"supported_features": 69})
    mock_cloud["shopping"].return_value = {
        "shoppingListRecipes": [],
        "shoppingListIngredients": [{"id": 1, "name": "Milch", "amount": "1", "unit": "l", "checked": False}],
    }
    await runtime["account"].async_refresh()
    async def _todo_stub(call):
        if call.service == "get_items":
            return {"todo.local_list": {"items": []}}
        return {}
    hass.services.async_register("todo", "get_items", _todo_stub, supports_response=True)
    hass.services.async_register("todo", "add_item", _todo_stub)
    hass.services.async_register("todo", "update_item", _todo_stub)
    copied = await hass.services.async_call(DOMAIN, "copy_shopping_list", {"target": "todo.local_list"}, blocking=True, return_response=True)
    assert "added" in copied

    assert await hass.config_entries.async_unload(eid)


async def test_coordinator_live_sensors_todo_calendar_and_wake(hass: HomeAssistant, config_entry: MockConfigEntry, mock_cloud) -> None:
    now = dt_util.now()
    day_str = now.date().isoformat()
    mock_cloud["shopping"].return_value = {
        "shoppingListRecipes": [{"id": 1, "recipe": {"id": 42, "name": "Suppe"}}],
        "shoppingListIngredients": [
            {"id": 10, "name": "Tomaten", "amount": "500", "unit": "g", "checked": False},
        ],
        "shoppingListCustomItems": [
            {"id": 20, "name": "Butter", "isChecked": False},
        ],
    }
    mock_cloud["planner"].return_value = {
        "weeklyPlanner": [
            {"id": 50, "plannedTime": f"{day_str} 12:00:00", "recipe": {"id": 42, "name": "Tomatensuppe"}},
        ]
    }
    await _setup(hass, config_entry)
    runtime = config_entry.runtime_data
    live = runtime[DATA_LIVE]
    coord = runtime["coordinator"]
    account = runtime["account"]

    # Coordinator error branches
    mock_cloud["devices"].side_effect = McAuthError("expired")
    with pytest.raises(ConfigEntryAuthFailed):
        await coord._async_update_data()
    mock_cloud["devices"].side_effect = McApiError(500, message="net")
    with pytest.raises(UpdateFailed):
        await coord._async_update_data()
    mock_cloud["devices"].side_effect = None

    mock_cloud["shopping"].side_effect = McAuthError("expired")
    with pytest.raises(ConfigEntryAuthFailed):
        await account._async_update_data()
    mock_cloud["shopping"].side_effect = aiohttp.ClientError("net")
    mock_cloud["planner"].side_effect = aiohttp.ClientError("net")
    with pytest.raises(UpdateFailed):
        await account._async_update_data()
    mock_cloud["shopping"].side_effect = None
    partial = await account._async_update_data()
    assert partial["shopping"] is not None and partial["planner"] is None
    mock_cloud["planner"].side_effect = None
    await account.async_refresh()

    # Live coordinator _verarbeiten with real extra_info JSON + sensors + binary_sensors
    import json
    extra = json.dumps({
        "commandType": "running",
        "recipeId": 42,
        "recipeName": "Tomatensuppe",
        "stepIndex": 1,
        "totalStep": 3,
        "mode": "manual",
        "targetTemp": 100,
        "speed": 2,
        "remainingSeconds": 120,
        "preheating": True,
        "scale": True,
    })
    msg = DeviceStatus(
        device_id="smart-1",
        device_model=LIVE_MODEL,
        iot_connection_status="CONNECT",
        event_timestamp=int(dt_util.utcnow().timestamp()),
        extra_info=extra,
    )
    with patch(f"{BASE}.get_recipe_for_display", AsyncMock(return_value={"id": 42, "name": "Tomatensuppe", "servingSizes": [{"steps": [{"title": "S1", "description": "Kochen"}]}]})):
        live._verarbeiten(msg)
        await hass.async_block_till_done()

    reg = er.async_get(hass)
    entries = er.async_entries_for_config_entry(reg, config_entry.entry_id)
    assert any(e.entity_id.endswith("_cooking_state") and hass.states.get(e.entity_id) is not None for e in entries)
    assert any(e.entity_id.endswith("_kitchen_status") and hass.states.get(e.entity_id) is not None for e in entries)
    assert live.connection_state("smart-1", "CONNECT", now) is True

    # Unknown model + disconnect + invalidate_before + _expire
    live._verarbeiten(DeviceStatus(device_id="other-1", device_model="MC_PLUS", iot_connection_status="CONNECT"))
    live._verarbeiten(DeviceStatus(
        device_id="smart-1", device_model=LIVE_MODEL, iot_connection_status="DISCONNECT",
        event_timestamp=int(dt_util.utcnow().timestamp()) + 1,
    ))
    assert live.connection_state("smart-1", "DISCONNECT", now + timedelta(seconds=2)) is False
    live.invalidate_before("smart-1", dt_util.utcnow() + timedelta(seconds=5))

    # Todo entity operations (update, rename error, delete)
    todo_eid = er.async_get(hass).async_get_entity_id("todo", DOMAIN, f"{config_entry.entry_id}_shopping_list")
    todo_entity = hass.data["entity_components"]["todo"].get_entity(todo_eid)
    assert todo_entity is not None
    with (
        patch(f"{BASE}.tick_custom_item", AsyncMock()),
        patch(f"{BASE}.tick_shopping_row", AsyncMock()),
        patch(f"{BASE}.delete_custom_item", AsyncMock()),
    ):
        items = todo_entity.todo_items or []
        assert items
        first = items[0]
        await todo_entity.async_update_todo_item(TodoItem(uid=first.uid, summary=first.summary, status=TodoItemStatus.COMPLETED))
        with pytest.raises(HomeAssistantError):
            await todo_entity.async_update_todo_item(TodoItem(uid=first.uid, summary="Other name", status=TodoItemStatus.COMPLETED))
        with pytest.raises(HomeAssistantError):
            await todo_entity.async_update_todo_item(TodoItem(uid="unknown-uid", summary="X", status=TodoItemStatus.COMPLETED))
        await todo_entity.async_delete_todo_items([first.uid])

    # Calendar entity operations
    cal_eid = er.async_get(hass).async_get_entity_id("calendar", DOMAIN, f"{config_entry.entry_id}_weekly_planner")
    cal_entity = hass.data["entity_components"]["calendar"].get_entity(cal_eid)
    assert cal_entity is not None
    events = await cal_entity.async_get_events(hass, now - timedelta(days=1), now + timedelta(days=2))
    assert len(events) == 1
    assert cal_entity.event is not None

    # Pairing issue + migration + wake helpers
    sync_pairing_issues(hass, config_entry, {"smart-1": {"modelName": LIVE_MODEL}, "other-1": {"modelName": "OTHER"}})
    assert ir.async_get(hass).async_get_issue(DOMAIN, f"smart_not_paired_{config_entry.entry_id}_smart-1") is not None
    remove_pairing_issues(hass, config_entry)
    assert ir.async_get(hass).async_get_issue(DOMAIN, f"smart_not_paired_{config_entry.entry_id}_smart-1") is None

    v1_entry = MockConfigEntry(domain=DOMAIN, title="V1", version=1, data={"region": "DE"})
    v1_entry.add_to_hass(hass)
    assert await async_migrate_entry(hass, v1_entry) is True

    assert wake_switch(config_entry) is None
    assert asleep_watts(config_entry) == 3.0
    assert wake_problem(hass, {CONF_WAKE: True, CONF_WAKE_SWITCH: ""}) is not None
    hass.states.async_set("switch.mc_plug", "on")
    assert wake_problem(hass, {CONF_WAKE: True, CONF_WAKE_SWITCH: "switch.mc_plug"}) == "wake_no_power"
    assert await wake_if_asleep(hass, "switch.mc_plug", None, 3.0) is False
