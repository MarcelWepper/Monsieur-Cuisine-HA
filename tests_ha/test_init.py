"""Setup, unload, diagnostics and the first config flow step in a real Home Assistant."""
from __future__ import annotations

import json

from homeassistant.config_entries import SOURCE_USER, ConfigEntryState
from homeassistant.core import HomeAssistant
from homeassistant.data_entry_flow import FlowResultType
from homeassistant.helpers import entity_registry as er
from homeassistant.setup import async_setup_component

from custom_components.monsieur_cuisine_cloud.const import DOMAIN
from custom_components.monsieur_cuisine_cloud.diagnostics import async_get_config_entry_diagnostics


async def test_setup_and_unload(hass: HomeAssistant, config_entry, mock_cloud) -> None:
    assert await async_setup_component(hass, "http", {})  # the sign-in callback view needs it
    config_entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(config_entry.entry_id)
    await hass.async_block_till_done()

    assert config_entry.state is ConfigEntryState.LOADED
    assert config_entry.runtime_data["coordinator"].data["own_recipes"] == 3
    mock_cloud["live_start"].assert_called_once()

    registry = er.async_get(hass)
    unique_ids = {e.unique_id for e in er.async_entries_for_config_entry(registry, config_entry.entry_id)}
    assert f"{config_entry.entry_id}_own_recipes" in unique_ids
    assert f"{config_entry.entry_id}_shopping_list" in unique_ids
    assert f"{config_entry.entry_id}_weekly_planner" in unique_ids
    assert hass.services.has_service(DOMAIN, "send_recipe")

    assert await hass.config_entries.async_unload(config_entry.entry_id)
    await hass.async_block_till_done()
    assert config_entry.state is ConfigEntryState.NOT_LOADED
    mock_cloud["live_stop"].assert_awaited_once()


async def test_diagnostics_are_redacted(hass: HomeAssistant, config_entry, mock_cloud) -> None:
    assert await async_setup_component(hass, "http", {})
    config_entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(config_entry.entry_id)
    await hass.async_block_till_done()

    diag = await async_get_config_entry_diagnostics(hass, config_entry)
    text = json.dumps(diag)
    for secret in ("secret-jwt-value", "companion-1", "user-1", "smart-1"):
        assert secret not in text
    assert diag["account_poll"]["devices"] == {"device_1": {"modelName": "MC3.0", "iotConnectionStatus": "CONNECT"}}


async def test_user_flow_starts_with_region_choice(hass: HomeAssistant) -> None:
    assert await async_setup_component(hass, "http", {})
    result = await hass.config_entries.flow.async_init(DOMAIN, context={"source": SOURCE_USER})
    assert result["type"] is FlowResultType.FORM
    assert result["step_id"] == "user"
    assert "region" in result["data_schema"].schema
    region = next(key for key in result["data_schema"].schema if key == "region")
    assert region.default() == "DE"


async def test_action_without_loaded_account_raises_translated_error(hass: HomeAssistant) -> None:
    import pytest
    from homeassistant.exceptions import ServiceValidationError

    assert await async_setup_component(hass, "http", {})
    assert await async_setup_component(hass, DOMAIN, {})
    assert hass.services.has_service(DOMAIN, "send_recipe")
    with pytest.raises(ServiceValidationError) as err:
        await hass.services.async_call(DOMAIN, "send_recipe", {"recipe": {"name": "Soup"}, "dry_run": True},
                                       blocking=True, return_response=True)
    assert err.value.translation_key == "account_not_loaded"
