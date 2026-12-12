"""Deep coverage tests for HA modules: __init__, coordinator, recipe_panel, http, recipe_services, sensor, cover_image."""
from __future__ import annotations

import asyncio
import base64
import io
import json
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch

import aiohttp
from PIL import Image
import pytest
from homeassistant.core import Context, HomeAssistant
from homeassistant.data_entry_flow import FlowResultType, UnknownFlow
from homeassistant.exceptions import HomeAssistantError, ServiceValidationError, Unauthorized
from homeassistant.helpers import device_registry as dr, entity_registry as er
from homeassistant.setup import async_setup_component
from homeassistant.util import dt as dt_util
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.monsieur_cuisine_cloud.const import (
    CONF_SMART_PAIRINGS,
    DATA_FLOW_FINISHING,
    DATA_FLOW_TOKENS,
    DATA_LIVE,
    DOMAIN,
    LIVE_MODEL,
)
from custom_components.monsieur_cuisine_cloud.http import McCallbackView
from custom_components.monsieur_cuisine_cloud.mcbridge.client import McApiError
from custom_components.monsieur_cuisine_cloud.mcbridge.grpcstatus import DeviceStatus
from custom_components.monsieur_cuisine_cloud.recipe_panel import _replace_cover, run_command
from custom_components.monsieur_cuisine_cloud.recipe_services import _download_cover, _read_local_cover

BASE = "custom_components.monsieur_cuisine_cloud.mcbridge.client.McClient"


class _Conn:
    def __init__(self, user) -> None:
        self.user = user
        self.results: list[tuple[int, object]] = []

    def send_result(self, msg_id: int, payload: object) -> None:
        self.results.append((msg_id, payload))

    def context(self, msg: dict) -> Context:
        return Context(user_id=self.user.id if self.user else None)


async def _setup(hass: HomeAssistant, entry: MockConfigEntry) -> None:
    assert await async_setup_component(hass, "http", {})
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()


async def test_coordinator_live_stream_loop_and_recipe_fetch(hass: HomeAssistant, config_entry: MockConfigEntry, mock_cloud) -> None:
    await _setup(hass, config_entry)
    live = config_entry.runtime_data[DATA_LIVE]

    # Run _laufen for one message + clean stream end + cancel
    extra = json.dumps({
        "commandType": "running", "recipeId": 42, "recipeName": "Suppe",
        "stepIndex": 1, "totalStep": 3, "targetTemp": 100, "speed": 2, "remainingSeconds": 60,
    })
    msg = DeviceStatus(
        device_id="smart-1", device_model=LIVE_MODEL, iot_connection_status="CONNECT",
        event_timestamp=int(dt_util.utcnow().timestamp()), extra_info=extra,
    )

    async def _fake_stream(*args, **kwargs):
        yield msg

    calls = 0

    async def _sleep_then_cancel(_secs: float) -> None:
        nonlocal calls
        calls += 1
        if calls >= 1:
            raise asyncio.CancelledError

    with (
        patch("custom_components.monsieur_cuisine_cloud.coordinator.stream_device_status", _fake_stream),
        patch("custom_components.monsieur_cuisine_cloud.coordinator.asyncio.sleep", _sleep_then_cancel),
        patch(f"{BASE}.get_recipe_for_display", AsyncMock(return_value={"id": 42, "name": "Suppe", "servingSizes": [{"id": 1, "steps": [{"title": "S1", "description": "Kochen"}]}]})),
    ):
        with pytest.raises(asyncio.CancelledError):
            await live._laufen()

    # Step_done transition + expire
    live._verarbeiten(msg)
    msg_done = DeviceStatus(
        device_id="smart-1", device_model=LIVE_MODEL, iot_connection_status="CONNECT",
        event_timestamp=int(dt_util.utcnow().timestamp()) + 1,
        extra_info=json.dumps({"commandType": "step_done", "recipeId": 42, "stepIndex": 1}),
    )
    live._verarbeiten(msg_done)
    assert "smart-1" in live.automatic_step_end
    live.invalidate_before("smart-1", dt_util.utcnow())
    assert "smart-1" not in live.data
    await live.async_stop()


async def test_http_callback_external_step_done_branches(hass: HomeAssistant) -> None:
    cb = McCallbackView()
    state = base64.urlsafe_b64encode(json.dumps({"fid": "f1", "s": "tok"}).encode()).decode().rstrip("=")
    hass.data.setdefault(DOMAIN, {})[DATA_FLOW_TOKENS] = {"f1": ("tok", "de")}

    def _req(query: dict[str, str]):
        return SimpleNamespace(app={"hass": hass}, query=query, headers={"Accept-Language": "de-DE"})

    # Case 1: dialog claims finish
    hass.data[DOMAIN][DATA_FLOW_FINISHING] = {"f1"}
    with (
        patch.object(hass.config_entries.flow, "async_configure", AsyncMock(return_value={"type": FlowResultType.EXTERNAL_STEP_DONE})),
        patch("custom_components.monsieur_cuisine_cloud.http._VORTRITT_TAKT", 0),
    ):
        resp = await cb.get(_req({"state": state, "code": "c1"}))
        assert resp.status == 200

    # Case 2: callback finishes itself -> UnknownFlow
    hass.data[DOMAIN][DATA_FLOW_FINISHING] = set()
    with (
        patch.object(hass.config_entries.flow, "async_configure", AsyncMock(side_effect=[{"type": FlowResultType.EXTERNAL_STEP_DONE}, UnknownFlow()])),
        patch("custom_components.monsieur_cuisine_cloud.http._VORTRITT_SCHRITTE", 1),
        patch("custom_components.monsieur_cuisine_cloud.http._VORTRITT_TAKT", 0),
        patch("custom_components.monsieur_cuisine_cloud.http._flow_offen", return_value=True),
    ):
        resp = await cb.get(_req({"state": state, "code": "c1"}))
        assert resp.status == 200

    # Case 3: callback finishes itself -> CREATE_ENTRY
    with (
        patch.object(hass.config_entries.flow, "async_configure", AsyncMock(side_effect=[{"type": FlowResultType.EXTERNAL_STEP_DONE}, {"type": FlowResultType.CREATE_ENTRY}])),
        patch("custom_components.monsieur_cuisine_cloud.http._VORTRITT_SCHRITTE", 1),
        patch("custom_components.monsieur_cuisine_cloud.http._VORTRITT_TAKT", 0),
        patch("custom_components.monsieur_cuisine_cloud.http._flow_offen", return_value=True),
    ):
        resp = await cb.get(_req({"state": state, "code": "c1"}))
        assert resp.status == 200


async def test_recipe_services_and_panel_error_branches(hass: HomeAssistant, config_entry: MockConfigEntry, mock_cloud, hass_admin_user, tmp_path: Path) -> None:
    await _setup(hass, config_entry)
    eid = config_entry.entry_id
    admin = _Conn(hass_admin_user)

    # _read_local_cover ok + too big
    small = tmp_path / "ok.png"
    small.write_bytes(b"1234")
    assert _read_local_cover(str(small)) == b"1234"
    big = tmp_path / "big.png"
    big.write_bytes(b"0" * (15 * 1024 * 1024 + 1))
    with pytest.raises(ValueError):
        _read_local_cover(str(big))

    # _download_cover invalid scheme + non-200 + ClientError
    with pytest.raises(HomeAssistantError):
        await _download_cover(hass, "ftp://example.com/a.jpg")

    class _BadResp:
        def __init__(self, status: int) -> None:
            self.status = status

        async def __aenter__(self):
            return self

        async def __aexit__(self, *args):
            return None

    fake_sess = MagicMock()
    fake_sess.get.return_value = _BadResp(404)
    with patch("custom_components.monsieur_cuisine_cloud.recipe_services.async_get_clientsession", return_value=fake_sess):
        with pytest.raises(HomeAssistantError):
            await _download_cover(hass, "https://example.com/missing.jpg")

    fake_sess.get.side_effect = aiohttp.ClientError("down")
    with patch("custom_components.monsieur_cuisine_cloud.recipe_services.async_get_clientsession", return_value=fake_sess):
        with pytest.raises(HomeAssistantError):
            await _download_cover(hass, "https://example.com/down.jpg")

    # set_recipe_cover with neither path nor url -> ServiceValidationError
    with pytest.raises(ServiceValidationError):
        await hass.services.async_call(DOMAIN, "set_recipe_cover", {"recipe_id": 7}, blocking=True)

    # _replace_cover errors: missing recipe_id, invalid cover, rewrite_would_lose, missing times, McApiError
    client = MagicMock()
    with pytest.raises(HomeAssistantError):
        await _replace_cover(hass, client, {})
    with pytest.raises(HomeAssistantError):
        await _replace_cover(hass, client, {"recipe_id": 7, "private_cover": {"details": "bad", "thumbnail": "bad"}})
    client.get_own_recipe = AsyncMock(return_value={"servingSizes": [{}, {}]})
    with pytest.raises(HomeAssistantError):
        await _replace_cover(hass, client, {"recipe_id": 7})
    client.get_own_recipe = AsyncMock(return_value={"servingSizes": [{"preparationTime": 0, "readyInTime": 0}]})
    with pytest.raises(HomeAssistantError):
        await _replace_cover(hass, client, {"recipe_id": 7})
    client.get_own_recipe = AsyncMock(side_effect=McApiError(500, message="boom"))
    with pytest.raises(HomeAssistantError):
        await _replace_cover(hass, client, {"recipe_id": 7})

    # Panel list/planner/shopping error branches
    with pytest.raises(HomeAssistantError):
        await run_command(hass, admin, {"id": 1, "action": "shopping_add", "account": eid})
    with pytest.raises(HomeAssistantError):
        await run_command(hass, admin, {"id": 2, "action": "list_add", "account": eid, "list_id": 0})
    with patch(f"{BASE}.list_custom_lists", AsyncMock(side_effect=McApiError(500, message="err"))):
        with pytest.raises(HomeAssistantError):
            await run_command(hass, admin, {"id": 3, "action": "lists", "account": eid})

    # __init__.py open_recipe_on_smart unpaired error + send_recipe validation errors
    with pytest.raises(HomeAssistantError):
        await hass.services.async_call(DOMAIN, "open_recipe_on_smart", {"recipe_id": 7}, blocking=True)
    with pytest.raises(ServiceValidationError):
        await hass.services.async_call(DOMAIN, "send_recipe", {"dry_run": True}, blocking=True)
