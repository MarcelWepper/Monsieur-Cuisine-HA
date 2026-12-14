"""The Lidl export and the one-off import inside Home Assistant."""
from __future__ import annotations

from typing import Any
from unittest.mock import AsyncMock, patch

import pytest
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError
from homeassistant.setup import async_setup_component

from custom_components.monsieur_cuisine_cloud import lidl_export, recipe_services
from custom_components.monsieur_cuisine_cloud.const import DOMAIN
from custom_components.monsieur_cuisine_cloud.kitchen_store import KitchenStore
from custom_components.monsieur_cuisine_cloud.recipe_panel import _mirror

_STORED: dict[str, Any] = {
    "name": "Suppe",
    "servingSizes": [{"amount": 4, "isDefault": True, "preparationTime": 10, "readyInTime": 20,
                      "ingredientGroups": [{"name": "", "ingredients": [{"name": "Kartoffeln", "amount": 500}]}],
                      "steps": [{"description": "Alles kochen."}]}],
}


def _client(**extra: Any) -> AsyncMock:
    client = AsyncMock()
    client.language = "de-DE"
    client.get_own_recipe.side_effect = lambda recipe_id: {**_STORED, "id": recipe_id}
    client.list_own_recipes.return_value = {"recipes": [{"id": 1}, {"id": 2}], "total": 2}
    for name, value in extra.items():
        setattr(client, name, value)
    return client


async def test_import_counts_a_recipe_that_cannot_be_read(hass: HomeAssistant) -> None:
    def read(recipe_id: int) -> dict[str, Any]:
        if recipe_id == 2:
            raise TimeoutError
        return {**_STORED, "id": recipe_id}

    store = KitchenStore(hass, "e1")
    client = _client()
    client.get_own_recipe.side_effect = read
    assert await lidl_export.import_own_recipes(client, store) == {
        "total": 2, "imported": 1, "empty": 0, "failed": 1,
    }


async def test_export_writes_a_private_recipe_and_editor_changes_are_mirrored(hass: HomeAssistant) -> None:
    store = KitchenStore(hass, "e2")
    client = _client()
    client.create_recipe.return_value = {"id": 900}
    client.upload_cover.return_value = 5
    async with store._lock:
        data = await store._ensure()
        data["recipes"]["app"] = {**_STORED, "id": 7, "firebaseId": "app", "firebaseSource": "own",
                                  "updatedAtMs": 1_797_000_000_000}
    with patch.object(lidl_export, "default_cover", return_value={"details": b"d", "thumbnail": b"t"}):
        assert await lidl_export.export_to_lidl(hass, client, store) == 1
    assert client.update_recipe.await_args.args[0] == 900

    runtime: Any = {"store": store, "client": client}
    await _mirror(runtime, "recipe_create", {}, {"recipe_id": 901})
    assert "901" in (await store._ensure())["recipes"]
    await _mirror(runtime, "recipe_delete", {}, {"deleted": 901})
    assert "901" not in (await store._ensure())["recipes"]
    client.get_own_recipe.side_effect = TimeoutError
    await _mirror(runtime, "recipe_save", {"recipe_id": 1}, {})  # logs, never raises
    await _mirror({}, "recipe_save", {"recipe_id": 1}, {})  # type: ignore[typeddict-item]


async def test_import_action(hass: HomeAssistant, config_entry: Any, mock_cloud: Any) -> None:
    assert await async_setup_component(hass, "http", {})
    config_entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(config_entry.entry_id)
    await hass.async_block_till_done()
    found = {"total": 0, "imported": 0, "empty": 0, "failed": 0}
    with patch.object(lidl_export, "import_own_recipes", AsyncMock(return_value=found)), \
            patch.object(recipe_services, "_sync_firebase", AsyncMock(return_value={"synced_recipes": 0})):
        answer = await hass.services.async_call(
            DOMAIN, "import_lidl_recipes", {}, blocking=True, return_response=True)
    assert answer["imported"] == 0
    with patch.object(lidl_export, "import_own_recipes", AsyncMock(side_effect=TimeoutError)), \
            pytest.raises(HomeAssistantError):
        await hass.services.async_call(DOMAIN, "import_lidl_recipes", {}, blocking=True, return_response=True)
