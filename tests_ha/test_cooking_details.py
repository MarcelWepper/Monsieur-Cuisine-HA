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


async def test_device_name_mode_and_next_step(hass: HomeAssistant) -> None:
    from types import SimpleNamespace

    from homeassistant.helpers import device_registry as dr
    from pytest_homeassistant_custom_component.common import MockConfigEntry

    entry = MockConfigEntry(domain=DOMAIN)
    entry.add_to_hass(hass)
    device = dr.async_get(hass).async_get_or_create(config_entry_id=entry.entry_id,
                                                    identifiers={(DOMAIN, "d1")}, name="Monsieur Cuisine")
    dr.async_get(hass).async_update_device(device.id, name_by_user="Küchenmaschine")
    registry = er.async_get(hass)
    status = registry.async_get_or_create("sensor", DOMAIN, "d1_kitchen_status").entity_id
    mode = registry.async_get_or_create("sensor", DOMAIN, "d1_device_mode").entity_id
    live = SimpleNamespace(recipes={"d1": {"x": 1}},
                           data={"d1": SimpleNamespace(step_index=3, serving_size_id=2)})
    runtime = {"live": live}
    seen = {}

    def fake_info(recipe, serving, step):
        seen.update(recipe=recipe, serving=serving, step=step)
        return {"text": "Zwiebeln anbraten"}

    with patch.object(cooking_panel, "kitchen_sensors", return_value=[status]), \
            patch.object(cooking_panel, "loaded_runtimes", return_value={entry.entry_id: runtime}), \
            patch.object(cooking_panel, "schritt_info", side_effect=fake_info):
        hass.states.async_set(status, "running", {"recipe": "Curry", "step": 3, "steps": 9})
        hass.states.async_set(mode, "kneten")
        details = cooking_panel.cooking_details(hass)
    assert details["device"] == "Küchenmaschine"
    assert details["mode"] == "kneten"
    assert details["nextInstruction"] == "Zwiebeln anbraten"
    assert seen == {"recipe": {"x": 1}, "serving": 2, "step": 4}


async def test_new_fields_are_left_out_when_unknown(hass: HomeAssistant) -> None:
    registry = er.async_get(hass)
    status = registry.async_get_or_create("sensor", DOMAIN, "d2_kitchen_status").entity_id
    mode = registry.async_get_or_create("sensor", DOMAIN, "d2_device_mode").entity_id
    with patch.object(cooking_panel, "kitchen_sensors", return_value=[status]), \
            patch.object(cooking_panel, "loaded_runtimes", return_value={}):
        hass.states.async_set(status, "running")
        hass.states.async_set(mode, "unknown")
        details = cooking_panel.cooking_details(hass)
    assert details == {"state": "running"}
