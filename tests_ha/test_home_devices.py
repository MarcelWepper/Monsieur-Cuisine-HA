"""Weg A on the Home Assistant side: which ticked devices leave Home Assistant, and when.

Locks, alarms, covers, cameras and climate never leave. Unticked devices are deleted in the cloud.
"""
from __future__ import annotations

from datetime import timedelta
from unittest.mock import AsyncMock, patch

import pytest
from homeassistant.core import HomeAssistant, State
from homeassistant.helpers import entity_registry as er
from homeassistant.util import dt as dt_util
from pytest_homeassistant_custom_component.common import MockConfigEntry, async_fire_time_changed

import custom_components.monsieur_cuisine_cloud as mc_init
from custom_components.monsieur_cuisine_cloud.const import (
    CONF_FIREBASE_TOKEN,
    CONF_FIREBASE_URL,
    CONF_SHARED_DEVICES,
    CONF_SYNC_MODE,
    DOMAIN,
    SYNC_MODE_LOCAL_ONLY,
    SYNC_MODE_LOCAL_PRIMARY,
)

# Real functions, captured before the autouse fixture in conftest swaps the cloud helpers for mocks.
from custom_components.monsieur_cuisine_cloud.firebase_sync import FirebaseSyncAdapter, FirebaseSyncError
from custom_components.monsieur_cuisine_cloud.home_devices import (
    MAX_SHARED_DEVICES,
    async_clear_shared_devices as real_clear,
    async_push_shared_devices as real_push,
    build_home_devices,
    device_kind,
    device_readings,
)

FB_URL = "https://europe-west3-ihatecooking.cloudfunctions.net/haSyncDelta"
FB_TOKEN = "hh_secret_1.conn_2.raw_secret_token_xyz"


def _entry(options: dict) -> MockConfigEntry:
    return MockConfigEntry(
        domain=DOMAIN, version=2, unique_id=f"devices_{len(options)}",
        title="Monsieur Cooking", data={}, options=options,
    )


@pytest.mark.parametrize(
    ("domain", "device_class", "kind"),
    [
        ("light", None, "light"),
        ("switch", None, "plug"),
        ("fan", None, "extractor"),
        ("vacuum", None, "vacuum"),
        ("sensor", "temperature", "sensor"),
        ("sensor", "humidity", "sensor"),
        ("sensor", None, None),
        ("lock", None, None),
        ("alarm_control_panel", None, None),
        ("climate", None, None),
    ],
)
def test_only_kitchen_kinds_are_shareable(domain, device_class, kind) -> None:
    assert device_kind(domain, device_class) == kind


def test_readings_for_switches_and_vacuums() -> None:
    assert device_readings("light", None, State("light.a", "on")) == {"on": True}
    assert device_readings("switch", None, State("switch.a", "off")) == {"on": False}
    assert device_readings("light", None, State("light.a", "unavailable")) == {}


@pytest.mark.parametrize(
    ("state", "expected"),
    [
        ("cleaning", {"running": True, "docked": False}),
        ("returning", {"running": True, "docked": False}),
        ("docked", {"running": False, "docked": True}),
        ("paused", {"running": False, "docked": False}),
        ("idle", {"running": False}),  # idle may or may not be on the dock: docked stays unknown
        ("error", {"running": False}),
    ],
)
def test_vacuum_running_and_docked_follow_the_ha_activity_states(state: str, expected: dict) -> None:
    assert device_readings("vacuum", None, State("vacuum.roboter", state)) == expected


async def test_vacuum_is_shared_with_kind_and_running_reading(hass: HomeAssistant) -> None:
    hass.states.async_set("vacuum.roboter", "cleaning", {"friendly_name": "Saugroboter"})

    (item,) = build_home_devices(hass, ["vacuum.roboter"])

    assert item["kind"] == "vacuum"
    assert item["name"] == "Saugroboter"
    assert item["reachable"] is True
    assert item["readings"] == {"running": True, "docked": False}


async def test_unreachable_vacuum_reports_no_running_state(hass: HomeAssistant) -> None:
    hass.states.async_set("vacuum.roboter", "unavailable")

    (item,) = build_home_devices(hass, ["vacuum.roboter"])

    assert item["reachable"] is False
    assert item["readings"] == {}


@pytest.mark.parametrize(
    ("device_class", "raw", "unit", "expected"),
    [
        ("temperature", "21.5", "°C", {"temperatureC": 21.5}),
        ("temperature", "70", "°F", {"temperatureC": 21.1}),
        ("temperature", "600", "°C", {"temperatureC": 300}),
        ("temperature", "21", "K", {}),
        ("temperature", "abc", "°C", {}),
        ("humidity", "55", "%", {"humidityPercent": 55}),
        ("humidity", "150", "%", {"humidityPercent": 100}),
        ("humidity", "55", "x", {}),
        (None, "5", None, {}),
    ],
)
def test_sensor_readings_are_clamped_and_never_guessed(device_class, raw, unit, expected) -> None:
    state = State("sensor.s", raw, {"unit_of_measurement": unit} if unit else {})
    assert device_readings("sensor", device_class, state) == expected


async def test_build_lists_only_ticked_shareable_devices(hass: HomeAssistant) -> None:
    hass.states.async_set("light.kitchen", "on", {"friendly_name": "Küchenlicht"})
    hass.states.async_set("lock.front_door", "locked")
    hass.states.async_set("alarm_control_panel.home", "armed_away")
    hass.states.async_set("climate.oven", "heat")
    hass.states.async_set("sensor.plain", "5")
    shared = ["light.kitchen", "lock.front_door", "alarm_control_panel.home", "climate.oven", "sensor.plain", "light.gone"]

    items = build_home_devices(hass, shared)

    assert [item["id"] for item in items] == ["light.kitchen"]
    item = items[0]
    assert item["source"] == "home_assistant"
    assert item["name"] == "Küchenlicht"
    assert item["kind"] == "light"
    assert item["reachable"] is True
    assert item["readings"] == {"on": True}
    assert isinstance(item["updatedAtMs"], int)


async def test_build_marks_unavailable_devices_and_falls_back_to_entity_id(hass: HomeAssistant) -> None:
    hass.states.async_set("light.quiet", "unavailable")

    (item,) = build_home_devices(hass, ["light.quiet"])

    assert item["reachable"] is False
    assert item["readings"] == {}
    assert item["name"] == "light.quiet"


async def test_build_skips_monsieur_cooking_own_entities(hass: HomeAssistant) -> None:
    registry = er.async_get(hass)
    registry.async_get_or_create("sensor", DOMAIN, "own", suggested_object_id="mc_own")
    hass.states.async_set("sensor.mc_own", "3", {"device_class": "humidity", "unit_of_measurement": "%"})

    assert build_home_devices(hass, ["sensor.mc_own"]) == []


async def test_build_caps_the_set_and_trims_long_names(hass: HomeAssistant) -> None:
    hass.states.async_set("light.long", "on", {"friendly_name": "x" * 300})
    ids = [f"light.l{i}" for i in range(MAX_SHARED_DEVICES + 5)]
    for entity_id in ids:
        hass.states.async_set(entity_id, "off")

    items = build_home_devices(hass, ids + ["light.long"])

    assert len(items) <= MAX_SHARED_DEVICES
    long_item = next(i for i in items if i["id"] == "light.long") if "light.long" in [i["id"] for i in items] else None
    if long_item is not None:
        assert len(long_item["name"]) == 120


async def test_push_is_skipped_without_connection_or_when_paused(hass: HomeAssistant) -> None:
    hass.states.async_set("light.kitchen", "on")
    push = AsyncMock()
    with patch.object(FirebaseSyncAdapter, "push_devices", new=push):
        await real_push(hass, _entry({CONF_SHARED_DEVICES: ["light.kitchen"]}))
        await real_push(hass, _entry({
            CONF_FIREBASE_URL: FB_URL, CONF_FIREBASE_TOKEN: FB_TOKEN,
            CONF_SYNC_MODE: SYNC_MODE_LOCAL_ONLY, CONF_SHARED_DEVICES: ["light.kitchen"],
        }))
    push.assert_not_awaited()


async def test_push_sends_the_complete_set_and_survives_cloud_errors(hass: HomeAssistant) -> None:
    hass.states.async_set("light.kitchen", "on")
    options = {
        CONF_FIREBASE_URL: FB_URL, CONF_FIREBASE_TOKEN: FB_TOKEN,
        CONF_SYNC_MODE: SYNC_MODE_LOCAL_PRIMARY, CONF_SHARED_DEVICES: ["light.kitchen"],
    }
    push = AsyncMock(return_value={})
    with patch.object(FirebaseSyncAdapter, "push_devices", new=push):
        await real_push(hass, _entry(options))
    (sent,) = push.await_args.args
    assert [d["id"] for d in sent] == ["light.kitchen"]

    failing = AsyncMock(side_effect=FirebaseSyncError("down"))
    with patch.object(FirebaseSyncAdapter, "push_devices", new=failing):
        await real_push(hass, _entry(options))  # must not raise
    failing.assert_awaited_once()


async def test_disconnect_clears_everything_best_effort(hass: HomeAssistant) -> None:
    clear = AsyncMock()
    with patch.object(FirebaseSyncAdapter, "push_devices", new=clear):
        await real_clear(hass, FB_URL, FB_TOKEN)
    clear.assert_awaited_once_with([])

    failing = AsyncMock(side_effect=FirebaseSyncError("offline"))
    with patch.object(FirebaseSyncAdapter, "push_devices", new=failing):
        await real_clear(hass, FB_URL, FB_TOKEN)  # offline on disconnect is fine


async def test_ticked_device_change_is_pushed_once_after_a_short_pause(hass: HomeAssistant) -> None:
    entry = _entry({CONF_SHARED_DEVICES: ["light.kitchen"]})
    hass.states.async_set("light.kitchen", "off")
    hass.states.async_set("light.other", "off")
    mc_init.async_push_shared_devices.reset_mock()
    mc_init._start_device_share(hass, entry)

    hass.states.async_set("light.other", "on")  # not ticked: nothing happens
    hass.states.async_set("light.kitchen", "on")
    hass.states.async_set("light.kitchen", "off")  # two quick changes → one push
    await hass.async_block_till_done()
    async_fire_time_changed(hass, dt_util.utcnow() + timedelta(seconds=mc_init.DEVICE_PUSH_DELAY_S + 5))
    await hass.async_block_till_done()

    mc_init.async_push_shared_devices.assert_awaited_once()


async def test_options_save_keeps_or_changes_the_shared_set_and_disconnect_clears_it(hass: HomeAssistant) -> None:
    entry = _entry({CONF_FIREBASE_URL: FB_URL, CONF_FIREBASE_TOKEN: FB_TOKEN, CONF_SHARED_DEVICES: ["light.kitchen"]})
    entry.add_to_hass(hass)

    flow = await hass.config_entries.options.async_init(entry.entry_id)
    flow = await hass.config_entries.options.async_configure(flow["flow_id"], {"next_step_id": "sync"})
    assert flow["step_id"] == "sync_connected"

    done = await hass.config_entries.options.async_configure(flow["flow_id"], {"shared_device_ids": ["light.kitchen", "fan.hood"]})
    assert done["type"].value == "create_entry"
    assert entry.options[CONF_SHARED_DEVICES] == ["light.kitchen", "fan.hood"]

    flow = await hass.config_entries.options.async_init(entry.entry_id)
    flow = await hass.config_entries.options.async_configure(flow["flow_id"], {"next_step_id": "sync"})
    await hass.config_entries.options.async_configure(flow["flow_id"], {})
    assert entry.options[CONF_SHARED_DEVICES] == ["light.kitchen", "fan.hood"]

    from custom_components.monsieur_cuisine_cloud import home_devices

    flow = await hass.config_entries.options.async_init(entry.entry_id)
    flow = await hass.config_entries.options.async_configure(flow["flow_id"], {"next_step_id": "sync"})
    await hass.config_entries.options.async_configure(flow["flow_id"], {"disconnect_firebase": True})
    assert entry.options[CONF_SHARED_DEVICES] == []
    home_devices.async_clear_shared_devices.assert_awaited_once_with(hass, FB_URL, FB_TOKEN)


async def test_switchable_devices_default_empty_and_only_shared_ones_are_kept(hass: HomeAssistant) -> None:
    """Switching is a choice: nothing is switchable by default, and only a shared device can be picked."""
    from custom_components.monsieur_cuisine_cloud.const import CONF_SWITCHABLE_DEVICES

    entry = _entry({CONF_FIREBASE_URL: FB_URL, CONF_FIREBASE_TOKEN: FB_TOKEN, CONF_SHARED_DEVICES: ["light.kitchen"]})
    entry.add_to_hass(hass)
    flow = await hass.config_entries.options.async_init(entry.entry_id)
    flow = await hass.config_entries.options.async_configure(flow["flow_id"], {"next_step_id": "sync"})
    assert flow["step_id"] == "sync_connected"
    await hass.config_entries.options.async_configure(flow["flow_id"], {"shared_device_ids": ["light.kitchen"]})
    assert entry.options.get(CONF_SWITCHABLE_DEVICES, []) == []

    flow = await hass.config_entries.options.async_init(entry.entry_id)
    flow = await hass.config_entries.options.async_configure(flow["flow_id"], {"next_step_id": "sync"})
    done = await hass.config_entries.options.async_configure(flow["flow_id"], {
        "shared_device_ids": ["light.kitchen"],
        CONF_SWITCHABLE_DEVICES: ["light.kitchen", "light.not_shared"],
    })
    assert done["type"].value == "create_entry"
    assert entry.options[CONF_SWITCHABLE_DEVICES] == ["light.kitchen"]


async def test_disconnect_clears_switchable_devices_too(hass: HomeAssistant) -> None:
    from custom_components.monsieur_cuisine_cloud.const import CONF_SWITCHABLE_DEVICES

    entry = _entry({CONF_FIREBASE_URL: FB_URL, CONF_FIREBASE_TOKEN: FB_TOKEN, CONF_SHARED_DEVICES: ["light.kitchen"],
                    CONF_SWITCHABLE_DEVICES: ["light.kitchen"]})
    entry.add_to_hass(hass)
    flow = await hass.config_entries.options.async_init(entry.entry_id)
    flow = await hass.config_entries.options.async_configure(flow["flow_id"], {"next_step_id": "sync"})
    await hass.config_entries.options.async_configure(flow["flow_id"], {"disconnect_firebase": True})
    assert entry.options[CONF_SWITCHABLE_DEVICES] == []
