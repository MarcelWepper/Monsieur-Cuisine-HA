"""Targeted coverage tests for remaining gaps in HA-layer modules."""
from __future__ import annotations

import asyncio
import base64
from datetime import timedelta
import io
import json
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch

from PIL import Image
import pytest

from homeassistant.auth.models import User
from homeassistant.auth.permissions import PolicyPermissions
from homeassistant.const import ATTR_DEVICE_ID
from homeassistant.core import Context, HomeAssistant
from homeassistant.data_entry_flow import FlowResultType
from homeassistant.exceptions import HomeAssistantError, ServiceValidationError, Unauthorized
from homeassistant.helpers import device_registry as dr, entity_registry as er
from homeassistant.setup import async_setup_component
from homeassistant.util import dt as dt_util
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.monsieur_cuisine_cloud.const import (
    ATTR_CONFIG_ENTRY_ID,
    ATTR_CONNECT_IF_NEEDED,
    ATTR_RECIPE_ID,
    CONF_COMPANION_APP_ID,
    CONF_JWT,
    CONF_LIST_STYLE,
    CONF_SHOPPING_LIST,
    CONF_SKIP_STAPLES,
    CONF_SMART_PAIRINGS,
    CONF_USER_ID,
    DATA_FLOW_TOKENS,
    DATA_LIVE,
    DOMAIN,
    LIVE_MODEL,
    SERVICE_ADD_RECIPES_TO_LIST,
    SERVICE_CREATE_RECIPE_LIST,
    SERVICE_DELETE_RECIPE_LIST,
    SERVICE_LIST_RECIPE_LISTS,
    SERVICE_LIST_RECIPES_IN_LIST,
    SERVICE_OPEN_RECIPE,
    SERVICE_REMOVE_RECIPES_FROM_LIST,
    SERVICE_RENAME_RECIPE_LIST,
    SERVICE_SEND_RECIPE,
)
from custom_components.monsieur_cuisine_cloud.cover_image import _crop_and_resize, _encode_jpeg_b64, render_cover
from custom_components.monsieur_cuisine_cloud.diagnostics import _status
from custom_components.monsieur_cuisine_cloud.http import McCallbackView
from custom_components.monsieur_cuisine_cloud.mcbridge.client import McApiError
from custom_components.monsieur_cuisine_cloud.mcbridge.grpcstatus import DeviceStatus
from custom_components.monsieur_cuisine_cloud.mcbridge.payload import STATUS_PRIVATE
from custom_components.monsieur_cuisine_cloud.mcbridge.status import DeviceLiveStatus
from custom_components.monsieur_cuisine_cloud.recipe_panel import run_command

BASE = "custom_components.monsieur_cuisine_cloud.mcbridge.client.McClient"


def _make_entry(hass: HomeAssistant, *, options: dict | None = None) -> MockConfigEntry:
    entry = MockConfigEntry(
        domain=DOMAIN,
        title="Test Account",
        unique_id="user-gaps-1",
        data={
            CONF_JWT: "fake-jwt",
            CONF_COMPANION_APP_ID: "comp-1",
            CONF_USER_ID: 42,
            CONF_SMART_PAIRINGS: {"smart-1": {"token": "tok-1", "companion_id": "comp-1"}},
        },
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


async def test_init_open_recipe_send_recipe_and_list_errors(hass: HomeAssistant) -> None:
    entry = _make_entry(hass)
    await _setup(hass, entry)
    live = entry.runtime_data[DATA_LIVE]

    # Non-admin user without entity permissions
    non_admin = SimpleNamespace(id="u-plain", is_active=True, name="Plain", is_admin=False, permissions=PolicyPermissions({}, None))

    # select_smart when device_id doesn't match
    with pytest.raises(HomeAssistantError):
        await hass.services.async_call(
            DOMAIN, SERVICE_OPEN_RECIPE,
            {ATTR_CONFIG_ENTRY_ID: entry.entry_id, ATTR_DEVICE_ID: "nonexistent", ATTR_RECIPE_ID: 7},
            blocking=True, return_response=True,
        )

    # Unauthorized non-admin + unknown user_id
    with patch.object(hass.auth, "async_get_user", AsyncMock(return_value=None)):
        with pytest.raises(Unauthorized):
            await hass.services.async_call(
                DOMAIN, SERVICE_OPEN_RECIPE,
                {ATTR_CONFIG_ENTRY_ID: entry.entry_id, ATTR_RECIPE_ID: 7},
                blocking=True, return_response=True, context=Context(user_id="ghost"),
            )
    with patch.object(hass.auth, "async_get_user", AsyncMock(return_value=non_admin)):
        with pytest.raises(Unauthorized):
            await hass.services.async_call(
                DOMAIN, SERVICE_OPEN_RECIPE,
                {ATTR_CONFIG_ENTRY_ID: entry.entry_id, ATTR_RECIPE_ID: 7},
                blocking=True, return_response=True, context=Context(user_id=non_admin.id),
            )

    # catalogue_unavailable (bad title / McApiError)
    with patch(f"{BASE}.get_recipe_for_display", AsyncMock(return_value={"id": 7, "name": "   "})):
        with pytest.raises(HomeAssistantError):
            await hass.services.async_call(
                DOMAIN, SERVICE_OPEN_RECIPE,
                {ATTR_CONFIG_ENTRY_ID: entry.entry_id, ATTR_RECIPE_ID: 7},
                blocking=True, return_response=True,
            )

    # connect_rejected, connection_unconfirmed, non-connected, await_existing, delivery_unknown
    with patch(f"{BASE}.get_recipe_for_display", AsyncMock(return_value={"id": 7, "name": "Suppe"})):
        with patch.object(live.recipe_requests, "ensure_connected", AsyncMock(side_effect=McApiError(400, 1, "nope"))):
            with pytest.raises(HomeAssistantError):
                await hass.services.async_call(
                    DOMAIN, SERVICE_OPEN_RECIPE,
                    {ATTR_CONFIG_ENTRY_ID: entry.entry_id, ATTR_RECIPE_ID: 7},
                    blocking=True, return_response=True,
                )
        with patch.object(live.recipe_requests, "ensure_connected", AsyncMock(side_effect=TimeoutError)):
            with pytest.raises(HomeAssistantError):
                await hass.services.async_call(
                    DOMAIN, SERVICE_OPEN_RECIPE,
                    {ATTR_CONFIG_ENTRY_ID: entry.entry_id, ATTR_RECIPE_ID: 7},
                    blocking=True, return_response=True,
                )
        with patch.object(live.recipe_requests, "ensure_connected", AsyncMock(return_value="connection_required")):
            with pytest.raises(HomeAssistantError):
                await hass.services.async_call(
                    DOMAIN, SERVICE_OPEN_RECIPE,
                    {ATTR_CONFIG_ENTRY_ID: entry.entry_id, ATTR_RECIPE_ID: 7},
                    blocking=True, return_response=True,
                )
        with (
            patch.object(live.recipe_requests, "ensure_connected", AsyncMock(return_value="connected")),
            patch.object(live.recipe_requests, "begin", side_effect=ValueError("busy")),
        ):
            with pytest.raises(HomeAssistantError):
                await hass.services.async_call(
                    DOMAIN, SERVICE_OPEN_RECIPE,
                    {ATTR_CONFIG_ENTRY_ID: entry.entry_id, ATTR_RECIPE_ID: 7},
                    blocking=True, return_response=True,
                )
        with (
            patch.object(live.recipe_requests, "ensure_connected", AsyncMock(return_value="connected")),
            patch(f"{BASE}.open_recipe", AsyncMock(side_effect=TimeoutError)),
        ):
            with pytest.raises(HomeAssistantError):
                await hass.services.async_call(
                    DOMAIN, SERVICE_OPEN_RECIPE,
                    {ATTR_CONFIG_ENTRY_ID: entry.entry_id, ATTR_RECIPE_ID: 7, ATTR_CONNECT_IF_NEEDED: True},
                    blocking=True, return_response=True,
                )

    # send_recipe: update existing recipe_id, private_unverified, McApiError, ValueError
    rec_body = {"title": "Updated", "ingredients": [{"line": "100 g Mehl"}], "steps": ["Mischen."]}
    with (
        patch(f"{BASE}.get_own_recipe", AsyncMock(return_value={"id": 9, "name": "Old"})),
        patch(f"{BASE}.update_recipe", AsyncMock(return_value={"id": 9, "status": 1})),
        patch.object(entry.runtime_data["coordinator"], "async_request_refresh", AsyncMock()),
    ):
        res = await hass.services.async_call(
            DOMAIN, SERVICE_SEND_RECIPE,
            {ATTR_CONFIG_ENTRY_ID: entry.entry_id, ATTR_RECIPE_ID: 9, "recipe": rec_body},
            blocking=True, return_response=True,
        )
        assert res["recipe_id"] == 9

    with patch(f"{BASE}.create_recipe", AsyncMock(side_effect=McApiError(500, 1, "boom"))):
        with pytest.raises(HomeAssistantError):
            await hass.services.async_call(
                DOMAIN, SERVICE_SEND_RECIPE,
                {ATTR_CONFIG_ENTRY_ID: entry.entry_id, "recipe": rec_body},
                blocking=True, return_response=True,
            )
    with patch(f"{BASE}.create_recipe", AsyncMock(side_effect=ValueError("bad"))):
        with pytest.raises(HomeAssistantError):
            await hass.services.async_call(
                DOMAIN, SERVICE_SEND_RECIPE,
                {ATTR_CONFIG_ENTRY_ID: entry.entry_id, "recipe": rec_body},
                blocking=True, return_response=True,
            )

    # Recipe list services: ValueError & McApiError branches + _resolve_translation_ids fallback/errors
    with patch(f"{BASE}.list_custom_lists", AsyncMock(side_effect=McApiError(500, 1, "e"))):
        with pytest.raises(HomeAssistantError):
            await hass.services.async_call(DOMAIN, SERVICE_LIST_RECIPE_LISTS, {ATTR_CONFIG_ENTRY_ID: entry.entry_id}, blocking=True, return_response=True)

    for svc, method, data in (
        (SERVICE_CREATE_RECIPE_LIST, "create_custom_list", {"name": "X"}),
        (SERVICE_RENAME_RECIPE_LIST, "rename_custom_list", {"list_id": 10, "name": "Y"}),
        (SERVICE_DELETE_RECIPE_LIST, "delete_custom_list", {"list_id": 10}),
        (SERVICE_LIST_RECIPES_IN_LIST, "list_recipes_in_list", {"list_id": 10}),
        (SERVICE_ADD_RECIPES_TO_LIST, "add_recipes_to_list", {"list_id": 10, "translation_ids": [1]}),
        (SERVICE_REMOVE_RECIPES_FROM_LIST, "remove_recipes_from_list", {"list_id": 10, "translation_ids": [1]}),
    ):
        with patch(f"{BASE}.{method}", AsyncMock(side_effect=ValueError("bad"))):
            with pytest.raises(ServiceValidationError):
                await hass.services.async_call(DOMAIN, svc, {ATTR_CONFIG_ENTRY_ID: entry.entry_id, **data}, blocking=True, return_response=True)
        with patch(f"{BASE}.{method}", AsyncMock(side_effect=McApiError(500, 1, "err"))):
            with pytest.raises(HomeAssistantError):
                await hass.services.async_call(DOMAIN, svc, {ATTR_CONFIG_ENTRY_ID: entry.entry_id, **data}, blocking=True, return_response=True)

    # _resolve_translation_ids: fallback from get_own_recipe McApiError -> get_recipe, missing translationId, empty ids
    with (
        patch(f"{BASE}.get_own_recipe", AsyncMock(side_effect=McApiError(404, 1, "nf"))),
        patch(f"{BASE}.get_recipe", AsyncMock(return_value={"id": 5, "translationId": 55})),
        patch(f"{BASE}.add_recipes_to_list", AsyncMock()),
    ):
        res = await hass.services.async_call(
            DOMAIN, SERVICE_ADD_RECIPES_TO_LIST,
            {ATTR_CONFIG_ENTRY_ID: entry.entry_id, "list_id": 10, "recipe_ids": [5]},
            blocking=True, return_response=True,
        )
        assert res["translation_ids"] == [55]

    with patch(f"{BASE}.get_own_recipe", AsyncMock(return_value={"id": 5})):
        with pytest.raises(ServiceValidationError):
            await hass.services.async_call(
                DOMAIN, SERVICE_ADD_RECIPES_TO_LIST,
                {ATTR_CONFIG_ENTRY_ID: entry.entry_id, "list_id": 10, "recipe_ids": [5]},
                blocking=True, return_response=True,
            )
    with pytest.raises(ServiceValidationError):
        await hass.services.async_call(
            DOMAIN, SERVICE_ADD_RECIPES_TO_LIST,
            {ATTR_CONFIG_ENTRY_ID: entry.entry_id, "list_id": 10},
            blocking=True, return_response=True,
        )


async def test_coordinator_stream_watchdog_errors_and_recipe_load(hass: HomeAssistant) -> None:
    entry = _make_entry(hass)
    await _setup(hass, entry)
    live = entry.runtime_data[DATA_LIVE]

    # _laufen: iteration 1 = watchdog TimeoutError, iteration 2 = RuntimeError (backoff), iteration 3 = CancelledError
    attempt = 0

    async def _stream_seq(*args, **kwargs):
        nonlocal attempt
        attempt += 1
        if attempt == 1:
            await asyncio.sleep(10)  # triggers wait_for TimeoutError
            yield DeviceStatus()
        elif attempt == 2:
            raise RuntimeError("grpc broken")
        else:
            raise asyncio.CancelledError

    sleeps: list[float] = []

    async def _sleep(secs: float) -> None:
        sleeps.append(secs)
        if len(sleeps) >= 2:
            raise asyncio.CancelledError

    with (
        patch("custom_components.monsieur_cuisine_cloud.coordinator.stream_device_status", _stream_seq),
        patch("custom_components.monsieur_cuisine_cloud.coordinator.LIVE_WATCHDOG", timedelta(milliseconds=10)),
        patch("custom_components.monsieur_cuisine_cloud.coordinator.asyncio.sleep", _sleep),
        patch.object(live._auth, "token", AsyncMock(return_value="fresh-tok")),
    ):
        with pytest.raises(asyncio.CancelledError):
            await live._laufen()
    assert len(sleeps) >= 2

    # _load_recipe success and error
    live._recipe_ids["smart-1"] = 42
    with patch(f"{BASE}.get_recipe_for_display", AsyncMock(return_value={"id": 42, "name": "Suppe"})):
        await live._load_recipe("smart-1", 42)
    assert live.recipes["smart-1"]["name"] == "Suppe"

    with patch(f"{BASE}.get_recipe_for_display", AsyncMock(side_effect=RuntimeError("nope"))):
        await live._load_recipe("smart-1", 42)

    # connection_state: disconnected older than last_usable -> None
    t1 = dt_util.utcnow()
    live.last_usable["smart-1"] = t1
    live.disconnected_at["smart-1"] = t1 - timedelta(seconds=30)
    assert live.connection_state("smart-1", None, None) is None
    await live.async_stop()


async def test_recipe_panel_local_list_permissions_and_search(hass: HomeAssistant) -> None:
    entry = _make_entry(hass, options={CONF_SHOPPING_LIST: "todo.bring", CONF_SKIP_STAPLES: True, CONF_LIST_STYLE: "products"})
    await _setup(hass, entry)

    admin = SimpleNamespace(id="u-adm", name="Admin", is_admin=True, permissions=PolicyPermissions({}, None))
    non_admin = SimpleNamespace(id="u-usr", name="User", is_admin=False, permissions=PolicyPermissions({}, None))

    hass.states.async_set("todo.bring", "0", {"supported_features": 69})
    hass.services.async_register("todo", "get_items", AsyncMock(return_value={"todo.bring": {"items": []}}), supports_response=True)
    hass.services.async_register("todo", "add_item", AsyncMock())
    hass.services.async_register("todo", "update_item", AsyncMock())

    # Local + Lidl where recipe 1 has ingredients (with staple skipped), recipe 2 has steps only, recipe 3 fails, and Lidl fails
    r1 = {"id": 1, "name": "Suppe", "servingSizes": [{"id": 1, "ingredients": [{"name": "Tomaten", "amount": "500", "unit": "g"}, {"name": "Salz", "amount": "1", "unit": "TL"}]}]}
    r2 = {"id": 2, "name": "StepOnly", "servingSizes": [{"id": 1, "steps": [{"description": "200 g Mehl zugeben"}]}]}
    r3 = {"id": 3, "name": "Empty", "servingSizes": [{"id": 1}]}

    async def _get_rec(rid: int, web: bool = False):
        if rid == 1:
            return r1
        if rid == 2:
            return r2
        if rid == 3:
            return r3
        raise McApiError(404, 1, "nf")

    with (
        patch(f"{BASE}.get_recipe", side_effect=_get_rec),
        patch(f"{BASE}.get_own_recipe", AsyncMock(side_effect=McApiError(404, 1, "nf"))),
        patch("custom_components.monsieur_cuisine_cloud.recipe_panel._add_to_shopping", AsyncMock(side_effect=HomeAssistantError(translation_domain=DOMAIN, translation_key="shopping_write_failed"))),
    ):
        c_adm = _conn(admin)
        await run_command(hass, c_adm, {
            "id": 1, "action": "shopping_add", "account": entry.entry_id,
            "targets": ["local", "lidl"], "recipe_ids": [1, 2, 3, 4],
        })
        res = c_adm.results[-1]
        assert "local" in res and "error" in res["lidl"]

    # Non-admin unauthorized on lidl, local, planner, shopping
    with pytest.raises(Unauthorized):
        await run_command(hass, _conn(non_admin), {"id": 2, "action": "shopping_add", "account": entry.entry_id, "targets": ["lidl"], "recipe_ids": [1]})
    with pytest.raises(Unauthorized):
        await run_command(hass, _conn(non_admin), {"id": 3, "action": "shopping_add", "account": entry.entry_id, "targets": ["local"], "recipe_ids": [1]})
    with pytest.raises(Unauthorized):
        await run_command(hass, _conn(non_admin), {"id": 4, "action": "planner", "account": entry.entry_id})
    with pytest.raises(Unauthorized):
        await run_command(hass, _conn(non_admin), {"id": 5, "action": "shopping", "account": entry.entry_id})

    # Invalid local target
    with pytest.raises(HomeAssistantError):
        await run_command(hass, _conn(admin), {"id": 6, "action": "shopping_add", "account": entry.entry_id, "targets": ["local"], "target": "todo.missing", "recipe_ids": [1]})

    # Unavailable planner / shopping
    entry.runtime_data["account"].data = {}
    with pytest.raises(HomeAssistantError):
        await run_command(hass, _conn(admin), {"id": 7, "action": "planner", "account": entry.entry_id})
    with pytest.raises(HomeAssistantError):
        await run_command(hass, _conn(admin), {"id": 8, "action": "shopping", "account": entry.entry_id})

    # Search multi-page + shopping/planner merge + error
    entry.runtime_data["account"].data = {
        "shopping": {"shoppingListRecipes": [{"recipe": {"id": 99, "name": "Tomatensuppe", "image": "https://i"}}]},
        "planner": [{"id": 1, "plannedTime": "2026-12-20 00:00:00", "recipe": {"id": 99, "name": "Tomatensuppe"}}],
    }
    with patch(f"{BASE}.list_own_recipes", AsyncMock(side_effect=[
        {"total": 35, "recipes": [{"id": 1, "name": "Tomatensuppe"}]},
        {"total": 35, "recipes": [{"id": 2, "name": "Kuchen"}]},
    ])):
        c_s = _conn(admin)
        await run_command(hass, c_s, {"id": 9, "action": "search", "account": entry.entry_id, "query": "tomaten", "page": 1})
        assert len(c_s.results[-1]["items"]) >= 2

    with patch(f"{BASE}.list_own_recipes", AsyncMock(side_effect=McApiError(500, 1, "down"))):
        with pytest.raises(HomeAssistantError):
            await run_command(hass, _conn(admin), {"id": 10, "action": "search", "account": entry.entry_id, "query": "", "page": 1})


async def test_diagnostics_cover_image_and_http_callback_gaps(hass: HomeAssistant) -> None:
    # diagnostics._status
    assert _status(None) is None
    assert _status("raw") == "'raw'"
    redacted = _status(DeviceLiveStatus(recipe_id=42, recipe_name="Secret", tags={1: b"\xaa\xbb"}))
    assert redacted["tags"] == {"1": "aabb"}

    # cover_image: wide, exact aspect, RGB, empty, size limit exceeded, zero size
    for size, mode in (((2000, 500), "RGB"), ((1560, 945), "RGB")):
        buf = io.BytesIO()
        Image.new(mode, size, (120, 80, 40)).save(buf, format="PNG")
        out = render_cover(buf.getvalue())
        assert "details" in out and "thumbnail" in out

    with pytest.raises(ValueError):
        render_cover(b"")
    with pytest.raises(ValueError):
        _crop_and_resize(SimpleNamespace(size=(0, 10)), (100, 100))  # type: ignore[arg-type]
    with patch("custom_components.monsieur_cuisine_cloud.cover_image.MAX_BASE64_LENGTH", 10):
        with pytest.raises(ValueError):
            _encode_jpeg_b64(Image.new("RGB", (100, 100), (1, 2, 3)))

    # http.McCallbackView: EXTERNAL_STEP_DONE -> wake FORM (ok + error), ABORT (already_configured + other), finish error
    cb = McCallbackView()
    state = base64.urlsafe_b64encode(json.dumps({"fid": "f1", "s": "tok"}).encode()).decode().rstrip("=")

    def _req():
        return SimpleNamespace(app={"hass": hass}, query={"state": state, "code": "c1"}, headers={"Accept-Language": "de-DE"})

    for side_effects in (
        [{"type": FlowResultType.EXTERNAL_STEP_DONE}, {"type": FlowResultType.FORM, "step_id": "wake"}, {"type": FlowResultType.CREATE_ENTRY}],
        [{"type": FlowResultType.EXTERNAL_STEP_DONE}, {"type": FlowResultType.FORM, "step_id": "wake"}, RuntimeError("wake fail")],
        [{"type": FlowResultType.EXTERNAL_STEP_DONE}, RuntimeError("finish fail")],
        [{"type": FlowResultType.ABORT, "reason": "already_configured"}],
        [{"type": FlowResultType.ABORT, "reason": "unknown_err"}],
    ):
        hass.data.setdefault(DOMAIN, {})[DATA_FLOW_TOKENS] = {"f1": ("tok", "de")}
        with (
            patch.object(hass.config_entries.flow, "async_configure", AsyncMock(side_effect=side_effects)),
            patch("custom_components.monsieur_cuisine_cloud.http._VORTRITT_TAKT", 0),
            patch("custom_components.monsieur_cuisine_cloud.http._flow_offen", return_value=True),
        ):
            resp = await cb.get(_req())
            assert resp.status in (200, 400)


async def test_copy_shopping_list_and_panel_extra_branches(hass: HomeAssistant) -> None:
    from custom_components.monsieur_cuisine_cloud import _check_recipe_size
    SERVICE_COPY_SHOPPING_LIST = "copy_shopping_list"

    _check_recipe_size("not-a-dict")
    with pytest.raises(HomeAssistantError):
        _check_recipe_size({"recipeIngredient": ["x"] * 301})

    entry = _make_entry(hass)
    await _setup(hass, entry)
    admin = SimpleNamespace(id="u-adm", name="Admin", is_admin=True, permissions=PolicyPermissions({}, None))
    non_admin = SimpleNamespace(id="u-usr", name="User", is_admin=False, permissions=PolicyPermissions({}, None))

    # copy_shopping_list: unauthorized, invalid target, unsupported features, unavailable shopping, add+update
    with patch.object(hass.auth, "async_get_user", AsyncMock(return_value=None)):
        with pytest.raises(Unauthorized):
            await hass.services.async_call(
                DOMAIN, SERVICE_COPY_SHOPPING_LIST,
                {ATTR_CONFIG_ENTRY_ID: entry.entry_id, "target": "todo.x"},
                blocking=True, return_response=True, context=Context(user_id="ghost"),
            )
    with patch.object(hass.auth, "async_get_user", AsyncMock(return_value=non_admin)):
        with pytest.raises(Unauthorized):
            await hass.services.async_call(
                DOMAIN, SERVICE_COPY_SHOPPING_LIST,
                {ATTR_CONFIG_ENTRY_ID: entry.entry_id, "target": "todo.x"},
                blocking=True, return_response=True, context=Context(user_id=non_admin.id),
            )
    with pytest.raises(HomeAssistantError):
        await hass.services.async_call(
            DOMAIN, SERVICE_COPY_SHOPPING_LIST,
            {ATTR_CONFIG_ENTRY_ID: entry.entry_id, "target": "sensor.not_todo"},
            blocking=True, return_response=True,
        )
    hass.states.async_set("todo.weak", "0", {"supported_features": 1})
    with pytest.raises(HomeAssistantError):
        await hass.services.async_call(
            DOMAIN, SERVICE_COPY_SHOPPING_LIST,
            {ATTR_CONFIG_ENTRY_ID: entry.entry_id, "target": "todo.weak"},
            blocking=True, return_response=True,
        )
    hass.states.async_set("todo.full", "0", {"supported_features": 69})
    entry.runtime_data["account"].data = {}
    with pytest.raises(HomeAssistantError):
        await hass.services.async_call(
            DOMAIN, SERVICE_COPY_SHOPPING_LIST,
            {ATTR_CONFIG_ENTRY_ID: entry.entry_id, "target": "todo.full"},
            blocking=True, return_response=True,
        )

    entry.runtime_data["account"].data = {
        "shopping": {
            "shoppingListRecipes": [
                {"id": 1, "recipe": {"name": "Suppe", "ingredients": [{"id": 10, "name": "Tomaten", "amount": "500", "unit": "g", "isTicked": False}]}},
            ],
            "shoppingListCustomItems": [{"id": 20, "name": "Brot", "isTicked": False}],
        }
    }
    add_mock = AsyncMock()
    upd_mock = AsyncMock()
    hass.services.async_register("todo", "get_items", AsyncMock(return_value={"todo.full": {"items": []}}), supports_response=True)
    hass.services.async_register("todo", "add_item", add_mock)
    hass.services.async_register("todo", "update_item", upd_mock)
    res = await hass.services.async_call(
        DOMAIN, SERVICE_COPY_SHOPPING_LIST,
        {ATTR_CONFIG_ENTRY_ID: entry.entry_id, "target": "todo.full", "dry_run": False},
        blocking=True, return_response=True,
    )
    assert res["added"] >= 1 and add_mock.called

    # recipe_panel extra error branches: chat/skill unauthorized, skill missing/not found, remove_recipe/clear errors
    with pytest.raises(Unauthorized):
        await run_command(hass, _conn(non_admin), {"id": 1, "action": "chat_list", "account": entry.entry_id})
    with pytest.raises(Unauthorized):
        await run_command(hass, _conn(non_admin), {"id": 2, "action": "skills_list", "account": entry.entry_id})
    with pytest.raises(HomeAssistantError):
        await run_command(hass, _conn(admin), {"id": 3, "action": "skill_get", "account": entry.entry_id})
    with pytest.raises(HomeAssistantError):
        await run_command(hass, _conn(admin), {"id": 4, "action": "skill_get", "account": entry.entry_id, "skill": "nonexistent_slug"})
    with pytest.raises(Unauthorized):
        await run_command(hass, _conn(non_admin), {"id": 5, "action": "clear", "account": entry.entry_id})

    with patch.object(entry.runtime_data["account"], "async_refresh", AsyncMock()):
        entry.runtime_data["account"].data = {}
        with pytest.raises(HomeAssistantError):
            await run_command(hass, _conn(admin), {"id": 6, "action": "clear", "account": entry.entry_id})
        entry.runtime_data["account"].data = {"shopping": {"shoppingListRecipes": [{"id": 1, "recipe": {"name": "S"}}]}}
        with patch(f"{BASE}.remove_shopping_recipe", AsyncMock(side_effect=McApiError(500, 1, "err"))):
            with pytest.raises(HomeAssistantError):
                await run_command(hass, _conn(admin), {"id": 7, "action": "remove_recipe", "account": entry.entry_id, "recipe_item": 1})


async def test_push_past_95_percent(hass: HomeAssistant, tmp_path) -> None:
    SERVICE_SET_RECIPE_COVER = "set_recipe_cover"
    from custom_components.monsieur_cuisine_cloud.mcbridge.cover import jpeg_bytes, saved_as_reviewed
    from custom_components.monsieur_cuisine_cloud.recipe_services import _download_cover

    entry = _make_entry(hass)
    await _setup(hass, entry)
    live = entry.runtime_data[DATA_LIVE]

    async def _hang() -> None:
        await asyncio.sleep(10)

    # coordinator.async_start + async_stop with active task, timer, and recipe_task
    with patch.object(live, "_laufen", _hang):
        live.async_start()
        live._expiry["smart-1"] = asyncio.get_running_loop().call_later(60, lambda: None)
        live._recipe_tasks["smart-1"] = asyncio.create_task(asyncio.sleep(10))
        await live.async_stop()
        assert live._task is None

    # recipe_services: set_recipe_cover with allowed missing file (OSError -> cover_image_invalid),
    # invalid image bytes (ValueError -> cover_image_invalid), oversized download
    bad_file = tmp_path / "missing.jpg"
    with patch.object(hass.config, "is_allowed_path", return_value=True):
        with pytest.raises(HomeAssistantError):
            await hass.services.async_call(
                DOMAIN, SERVICE_SET_RECIPE_COVER,
                {ATTR_CONFIG_ENTRY_ID: entry.entry_id, ATTR_RECIPE_ID: 7, "image_path": str(bad_file)},
                blocking=True, return_response=True,
            )
    corrupt = tmp_path / "bad.jpg"
    corrupt.write_bytes(b"not-an-image")
    with patch.object(hass.config, "is_allowed_path", return_value=True):
        with pytest.raises(HomeAssistantError):
            await hass.services.async_call(
                DOMAIN, SERVICE_SET_RECIPE_COVER,
                {ATTR_CONFIG_ENTRY_ID: entry.entry_id, ATTR_RECIPE_ID: 7, "image_path": str(corrupt)},
                blocking=True, return_response=True,
            )

    class _BigResp:
        status = 200

        class content:
            @staticmethod
            async def iter_chunked(_n):
                yield b"x" * 100

        async def __aenter__(self):
            return self

        async def __aexit__(self, *args):
            return None

    class _BigSess:
        def get(self, *args, **kwargs):
            return _BigResp()

    with (
        patch("custom_components.monsieur_cuisine_cloud.recipe_services.async_get_clientsession", return_value=_BigSess()),
        patch("custom_components.monsieur_cuisine_cloud.recipe_services.MAX_COVER_DOWNLOAD_BYTES", 10),
    ):
        with pytest.raises(HomeAssistantError):
            await _download_cover(hass, "https://example.com/big.jpg")

    # mcbridge/cover.py edge cases
    with pytest.raises(ValueError):
        jpeg_bytes(123)
    with pytest.raises(ValueError):
        jpeg_bytes("!!!not-base64!!!")
    with pytest.raises(ValueError):
        jpeg_bytes(base64.b64encode(b"not-jpeg").decode())
    assert saved_as_reviewed({"status": 1}, {"status": 6}) is False
    assert saved_as_reviewed({"status": 6, "name": "A"}, {"status": 6, "name": "B"}) is False

    # recipe_panel: chat_list via run_command (admin), accounts, recover error
    admin = SimpleNamespace(id="u-adm", name="Admin", is_admin=True, permissions=PolicyPermissions({}, None))
    c = _conn(admin)
    await run_command(hass, c, {"id": 1, "action": "accounts"})
    assert len(c.results[-1]) == 1
    await run_command(hass, c, {"id": 2, "action": "chats", "account": entry.entry_id})
    with pytest.raises(HomeAssistantError):
        await run_command(hass, c, {"id": 3, "action": "recover", "account": entry.entry_id, "token": "bad"})
    with pytest.raises(HomeAssistantError):
        await run_command(hass, c, {"id": 4, "action": "save", "account": entry.entry_id, "token": "bad"})


async def test_servings_scaling_across_local_list_panel_service_and_llm(hass: HomeAssistant) -> None:
    from custom_components.monsieur_cuisine_cloud.llm_api import AddToShoppingList
    from custom_components.monsieur_cuisine_cloud.mcbridge.local_list import scale_rows
    from homeassistant.helpers import llm

    rows = [("500", "g", "Tomaten"), ("nach Geschmack", "", "Salz")]
    assert scale_rows(rows, 1) == rows
    assert scale_rows(rows, 1.5) == [("750", "g", "Tomaten"), ("nach Geschmack", "", "Salz")]

    entry = _make_entry(hass, options={CONF_SHOPPING_LIST: "todo.bring"})
    await _setup(hass, entry)
    hass.states.async_set("todo.bring", "0", {"supported_features": 69})
    hass.services.async_register("todo", "get_items", AsyncMock(return_value={"todo.bring": {"items": []}}), supports_response=True)
    add_mock = AsyncMock()
    hass.services.async_register("todo", "add_item", add_mock)

    recipe = {
        "id": 10, "name": "Suppe",
        "servingSizes": [{"id": 1, "amount": 2, "ingredients": [{"name": "Tomaten", "amount": "500", "unit": "g"}]}],
    }
    with patch(f"{BASE}.get_recipe", AsyncMock(return_value=recipe)):
        # Service with servings=4 (scales 500 g -> 1000 g)
        res = await hass.services.async_call(
            DOMAIN, "add_to_shopping_list",
            {ATTR_CONFIG_ENTRY_ID: entry.entry_id, "recipe_ids": [10], "targets": ["local"], "target": "todo.bring", "servings": 4},
            blocking=True, return_response=True,
        )
        assert res["local"]["added"] == 1
        # Servings with >1 recipe raises HomeAssistantError
        with pytest.raises(HomeAssistantError):
            await hass.services.async_call(
                DOMAIN, "add_to_shopping_list",
                {ATTR_CONFIG_ENTRY_ID: entry.entry_id, "recipe_ids": [10, 11], "targets": ["local"], "target": "todo.bring", "servings": 4},
                blocking=True, return_response=True,
            )
        # LLM tool with servings
        tool = AddToShoppingList(entry.entry_id)
        ctx = llm.LLMContext(platform="test", context=Context(), language="de", assistant="conversation", device_id=None)
        llm_res = await tool.run(hass, ctx, {"recipe_ids": [10], "servings": 6})
        assert "local" in llm_res
