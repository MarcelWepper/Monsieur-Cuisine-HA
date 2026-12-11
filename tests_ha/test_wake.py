"""Waking a sleeping Smart through its smart plug, in a real Home Assistant."""
from __future__ import annotations

from unittest.mock import AsyncMock, patch

import pytest
from homeassistant.core import HomeAssistant, ServiceCall
from homeassistant.data_entry_flow import FlowResultType
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers import entity_registry as er
from homeassistant.setup import async_setup_component
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.monsieur_cuisine_cloud import wake
from custom_components.monsieur_cuisine_cloud.mcbridge.client import McApiError

PLUG = "switch.kitchen_plug"
POWER = "sensor.kitchen_plug_power"


def _plug(hass: HomeAssistant, *, meter: bool = True) -> list[str]:
    """A plug on its own device; returns the switch calls it receives."""
    owner = MockConfigEntry(domain="test")
    owner.add_to_hass(hass)
    device = dr.async_get(hass).async_get_or_create(config_entry_id=owner.entry_id, identifiers={("test", "plug")})
    registry = er.async_get(hass)
    registry.async_get_or_create("switch", "test", "plug", object_id_base="kitchen_plug",
                                 suggested_object_id="kitchen_plug", device_id=device.id, config_entry=owner)
    hass.states.async_set(PLUG, "on")
    if meter:
        registry.async_get_or_create("sensor", "test", "power", suggested_object_id="kitchen_plug_power",
                                     device_id=device.id, config_entry=owner, original_device_class="power")
        hass.states.async_set(POWER, "0.3", {"unit_of_measurement": "W"})
    calls: list[str] = []

    async def switch(call: ServiceCall) -> None:
        calls.append(call.service)
        hass.states.async_set(PLUG, "off" if call.service == "turn_off" else "on")

    hass.services.async_register("switch", "turn_off", switch)
    hass.services.async_register("switch", "turn_on", switch)
    return calls


@pytest.fixture(autouse=True)
def no_waiting():
    with patch.object(wake, "OFF_SECONDS", 0), patch.object(wake, "RETRY_SECONDS", 0):
        yield


def _asleep() -> McApiError:
    return McApiError(400, 80014, "General Error")


async def test_sleeping_smart_is_power_cycled_and_connected(hass: HomeAssistant) -> None:
    calls = _plug(hass)
    connect = AsyncMock(side_effect=[_asleep(), _asleep(), None])
    await wake.connect_waking(hass, PLUG, connect)
    assert calls == ["turn_off", "turn_on"]
    assert connect.await_count == 3


@pytest.mark.parametrize("reading", ["10", "800", "unavailable", "unknown"])
async def test_plug_stays_on_unless_it_is_known_to_be_idle(hass: HomeAssistant, reading: str) -> None:
    calls = _plug(hass)
    hass.states.async_set(POWER, reading, {"unit_of_measurement": "W"})
    with pytest.raises(McApiError):
        await wake.connect_waking(hass, PLUG, AsyncMock(side_effect=_asleep()))
    assert not calls


async def test_no_waking_when_off_or_for_another_refusal(hass: HomeAssistant) -> None:
    calls = _plug(hass)
    with pytest.raises(McApiError):
        await wake.connect_waking(hass, None, AsyncMock(side_effect=_asleep()))
    with pytest.raises(McApiError):
        await wake.connect_waking(hass, PLUG, AsyncMock(side_effect=McApiError(400, 10000, "Bad request")))
    assert not calls


async def test_a_smart_that_never_answers_ends_with_the_plug_on(hass: HomeAssistant) -> None:
    calls = _plug(hass)
    connect = AsyncMock(side_effect=_asleep())
    with pytest.raises(McApiError):
        await wake.connect_waking(hass, PLUG, connect)
    assert calls == ["turn_off", "turn_on"]
    assert connect.await_count == wake.RETRIES + 1


async def test_configure_offers_pairing_and_waking(hass: HomeAssistant, config_entry, mock_cloud) -> None:
    assert await async_setup_component(hass, "http", {})
    config_entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(config_entry.entry_id)
    await hass.async_block_till_done()
    _plug(hass, meter=False)

    menu = await hass.config_entries.options.async_init(config_entry.entry_id)
    assert menu["type"] is FlowResultType.MENU and menu["menu_options"] == ["pair", "wake"]
    form = await hass.config_entries.options.async_configure(menu["flow_id"], {"next_step_id": "wake"})
    assert form["step_id"] == "wake"
    missing = await hass.config_entries.options.async_configure(form["flow_id"], {"wake_smart": True})
    assert missing["errors"] == {"wake_switch": "wake_no_switch"}
    blind = await hass.config_entries.options.async_configure(
        form["flow_id"], {"wake_smart": True, "wake_switch": PLUG})
    assert blind["errors"] == {"wake_switch": "wake_no_power"}
    saved = await hass.config_entries.options.async_configure(form["flow_id"], {"wake_smart": False})
    assert saved["type"] is FlowResultType.CREATE_ENTRY
    assert wake.wake_switch(config_entry) is None
    await hass.config_entries.async_unload(config_entry.entry_id)
