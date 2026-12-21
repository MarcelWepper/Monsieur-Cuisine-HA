"""Free shopping items (not from a recipe): add through the to-do entity, tick and delete (H005 FR-06)."""
from __future__ import annotations

from unittest.mock import AsyncMock, patch

import pytest
from homeassistant.components.todo import TodoItem, TodoListEntityFeature
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import entity_registry as er
from homeassistant.setup import async_setup_component
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.monsieur_cuisine_cloud.const import DOMAIN
from custom_components.monsieur_cuisine_cloud.mcbridge.client import McApiError, McClient

BASE = "custom_components.monsieur_cuisine_cloud.mcbridge.client.McClient"


async def test_the_client_adds_a_free_item_with_name_and_amount() -> None:
    client = McClient.__new__(McClient)
    client._request = AsyncMock(return_value=None)  # type: ignore[method-assign]
    await client.add_custom_item("Eier", "6")
    client._request.assert_awaited_once_with(
        "POST", "api/v1/users/shoppingList/customItems", json={"name": "Eier", "amount": "6"})


async def _todo(hass: HomeAssistant, config_entry: MockConfigEntry):
    assert await async_setup_component(hass, "http", {})
    config_entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(config_entry.entry_id)
    await hass.async_block_till_done()
    entity_id = er.async_get(hass).async_get_entity_id("todo", DOMAIN, f"{config_entry.entry_id}_shopping_list")
    entity = hass.data["entity_components"]["todo"].get_entity(entity_id)
    assert entity is not None
    return entity


async def test_a_free_item_is_created_through_the_todo_entity(
    hass: HomeAssistant, config_entry: MockConfigEntry, mock_cloud
) -> None:
    entity = await _todo(hass, config_entry)
    assert entity.supported_features & TodoListEntityFeature.CREATE_TODO_ITEM
    with patch(f"{BASE}.add_custom_item", AsyncMock()) as add:
        await entity.async_create_todo_item(TodoItem(summary="  Eier ", description=" 6 "))
        add.assert_awaited_once_with("Eier", "6")
        add.reset_mock()
        await entity.async_create_todo_item(TodoItem(summary="Salz"))
        add.assert_awaited_once_with("Salz", "")


async def test_an_empty_name_or_a_failed_write_is_refused_and_reported(
    hass: HomeAssistant, config_entry: MockConfigEntry, mock_cloud
) -> None:
    entity = await _todo(hass, config_entry)
    with patch(f"{BASE}.add_custom_item", AsyncMock()) as add:
        with pytest.raises(HomeAssistantError) as empty:
            await entity.async_create_todo_item(TodoItem(summary="   "))
        assert empty.value.translation_key == "shopping_write_failed"
        add.assert_not_awaited()
    with patch(f"{BASE}.add_custom_item", AsyncMock(side_effect=McApiError(500, message="boom"))):
        with pytest.raises(HomeAssistantError) as failed:
            await entity.async_create_todo_item(TodoItem(summary="Eier"))
        assert failed.value.translation_key == "shopping_write_failed"


async def test_the_local_kitchen_adds_ticks_and_deletes_a_free_item(hass: HomeAssistant) -> None:
    from custom_components.monsieur_cuisine_cloud.const import CONF_MODE, CONF_REGION, MODE_LOCAL

    assert await async_setup_component(hass, "http", {})
    entry = MockConfigEntry(domain=DOMAIN, title="Local", unique_id="local_free_items",
                            data={CONF_MODE: MODE_LOCAL, CONF_REGION: "LOCAL"})
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    client = entry.runtime_data["client"]

    await client.add_custom_item("Eier", "6")
    items = (await client.get_shopping_list())["shoppingListCustomItems"]
    assert [(i["name"], i["amount"], i["isTicked"]) for i in items] == [("Eier", "6", False)]
    await client.tick_custom_item(items[0]["id"], True)
    assert (await client.get_shopping_list())["shoppingListCustomItems"][0]["isTicked"] is True
    await client.delete_custom_item(items[0]["id"])
    assert (await client.get_shopping_list())["shoppingListCustomItems"] == []
    with pytest.raises(McApiError):
        await client.add_custom_item("   ")


async def test_todo_add_item_accepts_the_amount_as_description(
    hass: HomeAssistant, config_entry: MockConfigEntry, mock_cloud
) -> None:
    """Home Assistant refuses `description` unless the entity declares SET_DESCRIPTION_ON_ITEM (seen live on 2.8.0)."""
    entity = await _todo(hass, config_entry)
    assert entity.supported_features & TodoListEntityFeature.SET_DESCRIPTION_ON_ITEM
    with patch(f"{BASE}.add_custom_item", AsyncMock()) as add:
        await hass.services.async_call(
            "todo", "add_item",
            {"entity_id": entity.entity_id, "item": "Eier", "description": "6"}, blocking=True)
        add.assert_awaited_once_with("Eier", "6")
