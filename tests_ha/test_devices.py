"""Appliances added to or removed from the account later: no reload needed."""
from __future__ import annotations

from homeassistant.core import HomeAssistant
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers import entity_registry as er
from homeassistant.setup import async_setup_component

from custom_components.monsieur_cuisine_cloud.const import DOMAIN

SMART_1 = {"id": "smart-1", "modelName": "MC3.0", "iotConnectionStatus": "CONNECT"}
SMART_2 = {"id": "smart-2", "modelName": "MC3.0", "iotConnectionStatus": "CONNECT"}


async def _setup(hass, config_entry):
    assert await async_setup_component(hass, "http", {})
    config_entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(config_entry.entry_id)
    await hass.async_block_till_done()


async def test_a_new_appliance_gets_entities_and_a_removed_one_leaves(hass: HomeAssistant, config_entry, mock_cloud) -> None:
    await _setup(hass, config_entry)
    entities, devices = er.async_get(hass), dr.async_get(hass)
    assert entities.async_get_entity_id("sensor", DOMAIN, "smart-1_kitchen_status")
    assert entities.async_get_entity_id("sensor", DOMAIN, "smart-2_kitchen_status") is None

    # A second Smart appears in the account.
    mock_cloud["devices"].return_value = [SMART_1, SMART_2]
    await config_entry.runtime_data["coordinator"].async_refresh()
    await hass.async_block_till_done()
    for key in ("kitchen_status", "cook_state", "recipe_request"):
        assert entities.async_get_entity_id("sensor", DOMAIN, f"smart-2_{key}")
    assert entities.async_get_entity_id("binary_sensor", DOMAIN, "smart-2_cloud_connection")
    assert entities.async_get_entity_id("binary_sensor", DOMAIN, "smart-2_preheat")
    assert devices.async_get_device_by_identifier((DOMAIN, "smart-2"), config_entry.entry_id)

    # The first one leaves the account: its device goes, the other stays.
    mock_cloud["devices"].return_value = [SMART_2]
    await config_entry.runtime_data["coordinator"].async_refresh()
    await hass.async_block_till_done()
    assert devices.async_get_device_by_identifier((DOMAIN, "smart-1"), config_entry.entry_id) is None
    assert devices.async_get_device_by_identifier((DOMAIN, "smart-2"), config_entry.entry_id)


async def test_an_empty_answer_removes_nothing(hass: HomeAssistant, config_entry, mock_cloud) -> None:
    await _setup(hass, config_entry)
    mock_cloud["devices"].return_value = []
    await config_entry.runtime_data["coordinator"].async_refresh()
    await hass.async_block_till_done()
    assert dr.async_get(hass).async_get_device_by_identifier((DOMAIN, "smart-1"), config_entry.entry_id)
