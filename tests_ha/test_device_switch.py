"""Stufe 2 switching in Home Assistant: allowlist, action rules, heating never ON, and the relay branch."""
from __future__ import annotations

from unittest.mock import AsyncMock

import pytest
from homeassistant.core import HomeAssistant

from custom_components.monsieur_cuisine_cloud.device_switch import (
    SwitchRefused,
    is_heating,
    refusal,
    switch_device,
)


def _register_services(hass: HomeAssistant) -> dict[str, AsyncMock]:
    calls: dict[str, AsyncMock] = {}
    for domain, service in (
        ("light", "turn_on"), ("light", "turn_off"), ("switch", "turn_on"), ("switch", "turn_off"),
        ("fan", "turn_on"), ("fan", "turn_off"), ("vacuum", "start"), ("vacuum", "pause"),
        ("vacuum", "return_to_base"),
    ):
        mock = AsyncMock()
        hass.services.async_register(domain, service, mock)
        calls[f"{domain}.{service}"] = mock
    return calls


def test_refusal_keeps_locks_alarms_and_covers_out() -> None:
    for entity in ("lock.haustuer", "alarm_control_panel.home", "cover.rollladen", "climate.wohnzimmer"):
        assert refusal(entity, "x", [entity], "on") == "not_switchable"


def test_refusal_needs_the_allowlist_and_a_known_action() -> None:
    assert refusal("light.kueche", "Küche", [], "on") == "not_allowed"
    assert refusal("light.kueche", "Küche", ["light.kueche"], "start") == "action_not_allowed"
    assert refusal("vacuum.putzbert", "P", ["vacuum.putzbert"], "on") == "action_not_allowed"


def test_heating_is_never_switched_on_but_can_be_switched_off() -> None:
    assert refusal("switch.heizung", "Heizung", ["switch.heizung"], "on") == "heating_never_on"
    assert refusal("switch.heizung", "Heizung", ["switch.heizung"], "off") is None
    assert is_heating("switch.steckdose", "Wasserkocher") is True
    assert is_heating("light.kueche", "Küchenlicht") is False


async def test_switch_device_runs_the_matching_service(hass: HomeAssistant) -> None:
    calls = _register_services(hass)
    hass.states.async_set("light.kueche", "off", {"friendly_name": "Küchenlicht"})
    hass.states.async_set("vacuum.putzbert", "docked", {"friendly_name": "Putzbert"})

    assert await switch_device(hass, ["light.kueche"], {"entityId": "light.kueche", "action": "on"}) == "on"
    assert await switch_device(hass, ["light.kueche"], {"entityId": "light.kueche", "action": "off"}) == "off"
    assert await switch_device(hass, ["vacuum.putzbert"], {"entityId": "vacuum.putzbert", "action": "return"}) == "return"
    await hass.async_block_till_done()

    assert calls["light.turn_on"].await_args.args[0].data == {"entity_id": "light.kueche"}
    assert calls["light.turn_off"].await_count == 1
    assert calls["vacuum.return_to_base"].await_count == 1


async def test_switch_device_reports_each_reason(hass: HomeAssistant) -> None:
    _register_services(hass)
    hass.states.async_set("light.kueche", "off", {"friendly_name": "Küchenlicht"})

    cases = {
        "invalid_request": {"entityId": 3, "action": "on"},
        "not_found": {"entityId": "light.gibt_es_nicht", "action": "on"},
        "not_allowed": {"entityId": "light.kueche", "action": "on"},
    }
    for reason, job in cases.items():
        allowed = [] if reason != "not_found" else ["light.gibt_es_nicht"]
        with pytest.raises(SwitchRefused) as info:
            await switch_device(hass, allowed if reason == "not_found" else [], job)
        assert info.value.translation_key == reason


async def test_switch_device_refuses_heating_on_from_the_state_name(hass: HomeAssistant) -> None:
    _register_services(hass)
    hass.states.async_set("switch.steckdose_9", "off", {"friendly_name": "Heizung Bad"})

    with pytest.raises(SwitchRefused) as info:
        await switch_device(hass, ["switch.steckdose_9"], {"entityId": "switch.steckdose_9", "action": "on"})
    assert info.value.translation_key == "heating_never_on"


def test_name_lock_refuses_locks_alarms_doors_and_gates_as_plain_switches() -> None:
    from custom_components.monsieur_cuisine_cloud.device_switch import refusal

    for entity_id, name in [
        ("switch.haustuer_summer", "Haustür Summer"),
        ("switch.wohnungstuer", "Wohnungstuer"),
        ("switch.alarm_sirene", "Sirene"),
        ("switch.gartentor", "Gartentor"),
        ("switch.hoftor", "Tor"),
        ("switch.schloss_steckdose", "Schloss"),
    ]:
        assert refusal(entity_id, name, [entity_id], "on") == "not_switchable"
        assert refusal(entity_id, name, [entity_id], "off") == "not_switchable"


def test_name_lock_allows_harmless_names_and_lights() -> None:
    from custom_components.monsieur_cuisine_cloud.device_switch import refusal

    for entity_id, name in [
        ("switch.torte_mixer", "Torte"),
        ("switch.motor_mixer", "Motor"),
        ("switch.stehlampe", "Stehlampe"),
        ("light.tuerlicht", "Tuerlicht"),
        ("switch.alarm_lampe", "Alarm-Lampe"),
        ("light.schloss_licht", "Schloss-Licht"),
    ]:
        assert refusal(entity_id, name, [entity_id], "on") is None


async def test_vacuum_start_pause_return_call_their_services_and_on_is_refused(hass: HomeAssistant) -> None:
    from custom_components.monsieur_cuisine_cloud.device_switch import refusal

    calls = _register_services(hass)
    hass.states.async_set("vacuum.putzbert", "docked", {"friendly_name": "Putzbert"})
    allowed = ["vacuum.putzbert"]

    assert await switch_device(hass, allowed, {"entityId": "vacuum.putzbert", "action": "start"}) == "start"
    assert await switch_device(hass, allowed, {"entityId": "vacuum.putzbert", "action": "pause"}) == "pause"
    await hass.async_block_till_done()
    assert calls["vacuum.start"].await_count == 1
    assert calls["vacuum.pause"].await_count == 1
    assert refusal("vacuum.putzbert", "Putzbert", allowed, "on") == "action_not_allowed"
    assert refusal("vacuum.putzbert", "Putzbert", [], "start") == "not_allowed"
