"""Spec H022: house roles from IHateCooking. Only facts decide a value; unknown values are left out."""
from __future__ import annotations

import pytest
from homeassistant.core import HomeAssistant
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers import entity_registry as er
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.monsieur_cuisine_cloud.home_devices import build_home_devices
from custom_components.monsieur_cuisine_cloud.house_roles import role_readings, valid_assignments


def _device_with(hass: HomeAssistant, name: str, entities: dict[str, tuple[str, dict]]) -> str:
    """One Home Assistant device with the given entities (object id -> (state, attributes))."""
    entry = MockConfigEntry(domain="test")
    entry.add_to_hass(hass)
    device = dr.async_get(hass).async_get_or_create(config_entry_id=entry.entry_id, identifiers={("test", name)})
    registry = er.async_get(hass)
    for object_id, (state, attributes) in entities.items():
        registry.async_get_or_create("sensor", "test", f"{name}_{object_id}", device_id=device.id,
                                     suggested_object_id=f"{name}_{object_id}")
        hass.states.async_set(f"sensor.{name}_{object_id}", state, attributes)
    return f"sensor.{name}_{next(iter(entities))}"


def test_only_home_assistant_assignments_of_known_roles_are_used() -> None:
    roles = {
        "solar": {"source": "home_assistant", "deviceId": "sensor.pv", "name": "PV"},
        "drucker": {"source": "homekit", "deviceId": "ABC", "name": "Drucker"},
        "unbekannt": {"source": "home_assistant", "deviceId": "sensor.x", "name": "X"},
        "licht": {"source": "home_assistant", "deviceId": "not an entity", "name": "Y"},
    }
    assert valid_assignments(roles) == {"solar": {"entity_id": "sensor.pv", "name": "PV"}}
    assert valid_assignments(None) == {}


async def test_solar_values_come_from_the_only_matching_entities(hass: HomeAssistant) -> None:
    entity = _device_with(hass, "pv", {
        "energy": ("1234.5", {"device_class": "energy", "state_class": "total_increasing", "unit_of_measurement": "kWh"}),
        "battery": ("64", {"device_class": "battery", "unit_of_measurement": "%"}),
    })
    assert role_readings(hass, "solar", entity) == {"yieldKwh": 1234.5, "batteryPercent": 64}


async def test_ambiguous_or_invalid_values_are_left_out(hass: HomeAssistant) -> None:
    entity = _device_with(hass, "pv2", {
        "energy_a": ("10", {"device_class": "energy", "state_class": "total_increasing", "unit_of_measurement": "kWh"}),
        "energy_b": ("20", {"device_class": "energy", "state_class": "total_increasing", "unit_of_measurement": "kWh"}),
        "battery": ("140", {"device_class": "battery", "unit_of_measurement": "%"}),
    })
    # two energy sensors: unknown which is the yield; 140 % is out of range
    assert role_readings(hass, "solar", entity) == {}


async def test_printer_progress_only_when_unique(hass: HomeAssistant) -> None:
    entity = _device_with(hass, "drk", {
        "progress": ("42", {"unit_of_measurement": "%", "state_class": "measurement"}),
    })
    assert role_readings(hass, "drucker", entity) == {"progressPercent": 42}


async def test_a_role_device_is_shared_without_being_ticked(hass: HomeAssistant) -> None:
    entity = _device_with(hass, "pv3", {
        "energy": ("5", {"device_class": "energy", "state_class": "total_increasing", "unit_of_measurement": "kWh"}),
    })
    roles = valid_assignments({"solar": {"source": "home_assistant", "deviceId": entity, "name": "PV"}})

    (item,) = build_home_devices(hass, [], roles)

    assert item["id"] == entity
    assert item["kind"] == "other"
    assert item["readings"] == {"yieldKwh": 5.0}


@pytest.mark.parametrize("role", ["solar", "drucker"])
async def test_missing_entity_gives_no_values(hass: HomeAssistant, role: str) -> None:
    assert role_readings(hass, role, "sensor.gibt_es_nicht") == {}
