"""What the app is told about a running cook."""
from __future__ import annotations

from unittest.mock import patch

from homeassistant.core import HomeAssistant
from homeassistant.helpers import entity_registry as er

from custom_components.monsieur_cuisine_cloud import cooking_panel
from custom_components.monsieur_cuisine_cloud.const import DOMAIN


async def test_details_of_the_running_step(hass: HomeAssistant) -> None:
    registry = er.async_get(hass)
    ids = {key: registry.async_get_or_create("sensor", DOMAIN, f"d1_{key}").entity_id
           for key in ("kitchen_status", "target_temperature", "speed")}
    with patch.object(cooking_panel, "kitchen_sensors", return_value=[ids["kitchen_status"]]):
        hass.states.async_set(ids["kitchen_status"], "stop")
        assert cooking_panel.cooking_details(hass) is None
        hass.states.async_set(ids["kitchen_status"], "running",
                              {"recipe": "Curry", "step": 3, "steps": 9, "instruction": "Andünsten",
                               "remaining_seconds": 90})
        hass.states.async_set(ids["target_temperature"], "130")
        hass.states.async_set(ids["speed"], "unknown")
        assert cooking_panel.cooking_details(hass) == {
            "state": "running", "recipe": "Curry", "instruction": "Andünsten",
            "step": 3, "steps": 9, "remainingSec": 90, "tempC": 130.0}
