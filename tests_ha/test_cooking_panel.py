"""The "Kochen" sidebar page exists only while a Smart is cooking."""
from __future__ import annotations

from unittest.mock import AsyncMock, patch

from homeassistant.core import HomeAssistant
from homeassistant.helpers import entity_registry as er
from homeassistant.setup import async_setup_component

from custom_components.monsieur_cuisine_cloud import cooking_panel
from custom_components.monsieur_cuisine_cloud.const import DOMAIN


async def test_the_page_follows_the_cooking_state(hass: HomeAssistant, config_entry, mock_cloud) -> None:
    assert await async_setup_component(hass, "http", {})
    hass.config.components.add("frontend")
    with patch("homeassistant.components.panel_custom.async_register_panel", AsyncMock()) as register, \
            patch("homeassistant.components.frontend.async_remove_panel") as remove:
        config_entry.add_to_hass(hass)
        assert await hass.config_entries.async_setup(config_entry.entry_id)
        await hass.async_block_till_done()
        kitchen = er.async_get(hass).async_get_entity_id("sensor", DOMAIN, "smart-1_kitchen_status")
        assert kitchen and cooking_panel.kitchen_sensors(hass) == [kitchen]
        register.reset_mock()  # the pairing and recipe panels registered themselves

        hass.states.async_set(kitchen, "running")
        await hass.async_block_till_done()
        register.assert_awaited_once()
        assert register.await_args.args[1:3] == ("mc-cooking", "mc-cooking-panel")
        assert register.await_args.kwargs["module_url"].endswith("/cooking.js")

        # Steps and pauses keep it; further updates do not register it twice.
        hass.states.async_set(kitchen, "pause")
        hass.states.async_set(kitchen, "step_done")
        await hass.async_block_till_done()
        register.assert_awaited_once()
        remove.assert_not_called()

        hass.states.async_set(kitchen, "finished")
        await hass.async_block_till_done()
        remove.assert_called_once()
        assert remove.call_args.args[1] == "mc-cooking"

        hass.states.async_set(kitchen, "start")
        await hass.async_block_till_done()
        assert register.await_count == 2
        assert await hass.config_entries.async_unload(config_entry.entry_id)
        await hass.async_block_till_done()
        assert remove.call_count == 2
