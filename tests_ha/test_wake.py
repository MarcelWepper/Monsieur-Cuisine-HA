"""Waking a sleeping Smart through its smart plug, in a real Home Assistant."""
from __future__ import annotations

import asyncio
from unittest.mock import patch

import pytest
from homeassistant.core import HomeAssistant, ServiceCall
from homeassistant.data_entry_flow import FlowResultType
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers import entity_registry as er
from homeassistant.setup import async_setup_component
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.monsieur_cuisine_cloud import wake

PLUG_OFF_SECONDS = wake.OFF_SECONDS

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
    with patch.object(wake, "OFF_SECONDS", 0):
        yield


@pytest.mark.parametrize("reading", ["0", "0.3", "2.9"])
async def test_sleeping_smart_is_power_cycled(hass: HomeAssistant, reading: str) -> None:
    calls = _plug(hass)
    hass.states.async_set(POWER, reading, {"unit_of_measurement": "W"})
    assert await wake.wake_if_asleep(hass, PLUG, None)
    assert calls == ["turn_off", "turn_on"]


@pytest.mark.parametrize("reading", ["3", "5.8", "800", "unavailable", "unknown"])
async def test_plug_stays_on_unless_it_shows_a_sleeping_smart(hass: HomeAssistant, reading: str) -> None:
    calls = _plug(hass)
    hass.states.async_set(POWER, reading, {"unit_of_measurement": "W"})
    assert not await wake.wake_if_asleep(hass, PLUG, None)
    assert not calls


async def test_the_threshold_is_an_option(hass: HomeAssistant) -> None:
    calls = _plug(hass)
    hass.states.async_set(POWER, "4", {"unit_of_measurement": "W"})
    assert not await wake.wake_if_asleep(hass, PLUG, None)
    assert await wake.wake_if_asleep(hass, PLUG, None, 4.5)
    assert calls == ["turn_off", "turn_on"]
    entry = MockConfigEntry(domain="test", options={"asleep_watts": 4.5})
    assert wake.asleep_watts(entry) == 4.5
    assert wake.asleep_watts(MockConfigEntry(domain="test")) == 3


async def test_plug_stays_on_during_a_programme(hass: HomeAssistant) -> None:
    calls = _plug(hass)
    hass.states.async_set("sensor.kitchen_status", "running")
    assert not await wake.wake_if_asleep(hass, PLUG, "sensor.kitchen_status")
    assert not calls


async def test_configure_offers_pairing_and_waking(hass: HomeAssistant, config_entry, mock_cloud) -> None:
    assert await async_setup_component(hass, "http", {})
    config_entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(config_entry.entry_id)
    await hass.async_block_till_done()
    _plug(hass, meter=False)

    menu = await hass.config_entries.options.async_init(config_entry.entry_id)
    assert menu["type"] is FlowResultType.MENU and menu["menu_options"] == ["sync", "pair", "wake", "shopping", "assistant", "relay"]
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


@pytest.mark.parametrize("allowed", [False, True])
async def test_wake_requires_plug_control(hass: HomeAssistant, hass_admin_user, hass_read_only_user, allowed) -> None:
    from homeassistant.core import Context
    from homeassistant.exceptions import Unauthorized

    calls = _plug(hass)
    user = hass_admin_user if allowed else hass_read_only_user
    context = Context(user_id=user.id)
    if not allowed:
        with pytest.raises(Unauthorized):
            await wake.wake_if_asleep(hass, PLUG, None, context=context)
        assert not calls
        return

    contexts = []
    for service in ("turn_off", "turn_on"):
        async def record(call: ServiceCall) -> None:
            contexts.append(call.context)

        hass.services.async_register("switch", service, record)
    assert await wake.wake_if_asleep(hass, PLUG, None, context=context)
    assert contexts == [context, context]


async def test_the_plug_stays_off_for_twenty_seconds_and_always_comes_back_on(hass: HomeAssistant) -> None:
    assert PLUG_OFF_SECONDS == 20
    calls = _plug(hass)
    waits: list[float] = []

    async def record(seconds: float) -> None:
        waits.append(seconds)
        assert calls == ["turn_off"]

    with patch.object(wake, "OFF_SECONDS", PLUG_OFF_SECONDS), patch.object(wake.asyncio, "sleep", new=record):
        assert await wake.wake_if_asleep(hass, PLUG, None)
    assert waits == [20] and calls == ["turn_off", "turn_on"]

    calls.clear()

    async def give_up(seconds: float) -> None:
        raise asyncio.CancelledError

    with patch.object(wake.asyncio, "sleep", new=give_up), pytest.raises(asyncio.CancelledError):
        await wake.wake_if_asleep(hass, PLUG, None)
    assert calls == ["turn_off", "turn_on"], "the plug must not stay off when the caller gives up"


async def test_a_reading_that_arrives_late_is_checked_again_before_the_plug_is_touched(
    hass: HomeAssistant, hass_admin_user
) -> None:
    """The plug's meter can lag: if the Smart is awake by the time the caller is resolved, nothing is switched."""
    from homeassistant.core import Context

    calls = _plug(hass)
    real = hass.auth.async_get_user

    async def resolve_then_report_power(user_id: str):
        hass.states.async_set(POWER, "5.8", {"unit_of_measurement": "W"})  # the late reading: awake
        return await real(user_id)

    with patch.object(hass.auth, "async_get_user", new=resolve_then_report_power):
        assert not await wake.wake_if_asleep(hass, PLUG, None, context=Context(user_id=hass_admin_user.id))
    assert calls == []
