"""Einkaufsliste des Kontos als Home-Assistant-Aufgabenliste (``todo``).

Zwei Quellen in einer Liste: Rezept-Zutaten (verschachtelt unter
``shoppingListRecipes[].recipe.ingredients[]``) und freie Einträge
(``shoppingListCustomItems[]``). Die Aufbereitung steckt HA-frei in
``mcbridge/account.py``; hier wird nur in ``TodoItem`` gewickelt.

Creating a free item (name and amount) writes through the same routes. Ticking a line writes back through the companion app's routes (all rows behind a
summed line). Deleting works for free items; a recipe ingredient can only leave
the list together with its recipe (panel, "By recipe"), as in the app.
"""
from __future__ import annotations

from collections.abc import Sequence
from typing import Any

from homeassistant.components.todo import TodoItem, TodoItemStatus, TodoListEntity, TodoListEntityFeature
from homeassistant.exceptions import HomeAssistantError
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import DATA_ACCOUNT, DOMAIN
from .coordinator import McAccountCoordinator
from .entity import main_device_id
from .mcbridge.account import ShoppingEntry, shopping_entries
from .mcbridge.client import McApiError, McClient

import aiohttp

# Writes to the cloud shopping list one at a time.
PARALLEL_UPDATES = 1


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry, add: AddEntitiesCallback) -> None:
    daten = entry.runtime_data
    add([McShoppingList(daten[DATA_ACCOUNT], entry.entry_id, main_device_id(daten["coordinator"]), daten.get("client"))])


class McShoppingList(CoordinatorEntity[McAccountCoordinator], TodoListEntity):
    """Die Einkaufsliste als eine HA-Aufgabenliste: abhaken und freie Einträge löschen."""

    _attr_has_entity_name = True
    _attr_supported_features = (TodoListEntityFeature.CREATE_TODO_ITEM | TodoListEntityFeature.UPDATE_TODO_ITEM
                                | TodoListEntityFeature.DELETE_TODO_ITEM
                                | TodoListEntityFeature.SET_DESCRIPTION_ON_ITEM)
    _attr_translation_key = "shopping_list"

    def __init__(self, coordinator: McAccountCoordinator, entry_id: str,
                 device_id: str | None = None, client: McClient | None = None) -> None:
        super().__init__(coordinator)
        self._client = client
        self._attr_unique_id = f"{entry_id}_shopping_list"
        if device_id:
            self._attr_device_info = DeviceInfo(identifiers={(DOMAIN, device_id)})

    @property
    def available(self) -> bool:
        return super().available and (self.coordinator.data or {}).get("shopping") is not None

    @property
    def todo_items(self) -> list[TodoItem] | None:
        if not self.available:
            return None
        shopping = (self.coordinator.data or {}).get("shopping")
        return [
            TodoItem(
                summary=e.summary,
                uid=e.uid,
                status=TodoItemStatus.COMPLETED if e.ticked else TodoItemStatus.NEEDS_ACTION,
            )
            for e in shopping_entries(shopping)
        ]

    def _entry(self, uid: str | None) -> ShoppingEntry | None:
        shopping = (self.coordinator.data or {}).get("shopping")
        found = next((e for e in shopping_entries(shopping) if uid and e.uid == uid), None)
        if found is None or not found.refs:
            raise HomeAssistantError(translation_domain=DOMAIN, translation_key="shopping_item_unknown")
        return found

    async def async_create_todo_item(self, item: TodoItem) -> None:
        """A free item: the summary is the name, the description the amount."""
        client = self._client
        name = (item.summary or "").strip()
        if client is None or not name:
            raise HomeAssistantError(translation_domain=DOMAIN, translation_key="shopping_write_failed")
        await self._write([(client.add_custom_item, name, (item.description or "").strip())])

    async def async_update_todo_item(self, item: TodoItem) -> None:
        entry = self._entry(item.uid)
        client = self._client
        assert client is not None and entry is not None  # _entry raises for unknown lines
        if item.summary is not None and item.summary != entry.summary:
            raise HomeAssistantError(translation_domain=DOMAIN, translation_key="shopping_rename_unsupported")
        ticked = item.status == TodoItemStatus.COMPLETED
        if ticked != entry.ticked:
            await self._write([(client.tick_custom_item, ref[1], ticked) if ref[0] == "c"
                               else (client.tick_shopping_row, ref[1], ref[2], ticked) for ref in entry.refs])

    async def async_delete_todo_items(self, uids: list[str]) -> None:
        client = self._client
        entries = [entry for uid in uids if (entry := self._entry(uid)) is not None]
        assert client is not None
        if any(ref[0] != "c" for entry in entries for ref in entry.refs):
            raise HomeAssistantError(translation_domain=DOMAIN, translation_key="shopping_delete_recipe_line")
        await self._write([(client.delete_custom_item, ref[1]) for entry in entries for ref in entry.refs])

    async def _write(self, calls: Sequence[tuple[Any, ...]]) -> None:
        # Refresh right away (not debounced) so a quick second tick sees the new state.
        try:
            for call, *args in calls:
                await call(*args)
        except (McApiError, aiohttp.ClientError, TimeoutError) as err:
            raise HomeAssistantError(translation_domain=DOMAIN, translation_key="shopping_write_failed") from err
        finally:
            await self.coordinator.async_refresh()
