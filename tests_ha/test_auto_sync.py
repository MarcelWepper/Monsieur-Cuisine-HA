"""The shared to-do list and the account are kept in step: the newest change wins."""
from __future__ import annotations

from typing import Any
from unittest.mock import AsyncMock, patch

from homeassistant.core import HomeAssistant, ServiceCall, SupportsResponse
from homeassistant.exceptions import HomeAssistantError

from custom_components.monsieur_cuisine_cloud import auto_sync, lidl_export, shopping_sync
from custom_components.monsieur_cuisine_cloud.kitchen_store import KitchenStore

TARGET = "todo.einkauf"


def _todo(hass: HomeAssistant, *rows: tuple[str, str]) -> list[dict[str, Any]]:
    """A to-do list behaving like Bring!: entries with uid, status and description."""
    items = [{"uid": f"u{i}", "summary": name, "status": status, "description": ""}
             for i, (name, status) in enumerate(rows)]

    async def get(call: ServiceCall) -> dict[str, Any]:
        return {TARGET: {"items": [dict(row) for row in items]}}

    async def add(call: ServiceCall) -> None:
        items.append({"uid": f"u{len(items)}", "summary": call.data["item"], "status": "needs_action",
                      "description": call.data.get("description") or ""})

    async def update(call: ServiceCall) -> None:
        row = next(r for r in items if r["uid"] == call.data["item"])
        row.update({k: call.data[k] or "" for k in ("status", "description") if k in call.data})

    hass.services.async_register("todo", "get_items", get, supports_response=SupportsResponse.ONLY)
    hass.services.async_register("todo", "add_item", add)
    async def remove(call: ServiceCall) -> None:
        items[:] = [r for r in items if r["uid"] not in call.data["item"]]

    hass.services.async_register("todo", "update_item", update)
    hass.services.async_register("todo", "remove_item", remove)
    hass.states.async_set(TARGET, "1")
    return items


async def _by_name(store: KitchenStore) -> dict[str, dict[str, Any]]:
    return {i["name"]: i for i in await store.list_shopping(include_deleted=True)}


async def test_both_lists_follow_each_other_including_removals(hass: HomeAssistant) -> None:
    items = _todo(hass, ("Milch", "needs_action"), ("Senf", "completed"), ("Eier", "completed"))
    store = KitchenStore(hass, "s1")
    await store.upsert_shopping_item("app-1", name="Mehl", amount="500", unit="g", source="app")
    await store.upsert_shopping_item("app-2", name="eier", source="app")
    await store.upsert_shopping_item("app-3", name="Mehl", source="app")  # waits for a merge
    await store.upsert_shopping_item("app-4", name="Alt", checked=True, source="app")

    assert await shopping_sync.sync_shopping(hass, store, TARGET) == 1
    mine = await _by_name(store)
    assert "Milch" in mine and "Senf" not in mine
    assert [(r["summary"], r["status"], r["description"]) for r in items][2:] == [
        ("Eier", "needs_action", ""), ("Mehl", "needs_action", "500 g")]
    assert await shopping_sync.sync_shopping(hass, store, TARGET) == 0

    # ticked and changed on either side
    await store.set_shopping_checked("app-1", True)
    items[0]["status"] = "completed"
    items[2]["description"] = "10 Stück"
    assert await shopping_sync.sync_shopping(hass, store, TARGET) == 2
    mine = await _by_name(store)
    assert items[3]["status"] == "completed" and mine["Milch"]["checked"] and mine["eier"]["amount"] == "10 Stück"
    await store.upsert_shopping_item("app-2", name="eier", amount="6", source="app")
    await shopping_sync.sync_shopping(hass, store, TARGET)
    assert items[2]["description"] == "6"

    # deleted in the app: removed over there, what was never shared stays
    await store.delete_shopping_item("app-2")
    await shopping_sync.sync_shopping(hass, store, TARGET)
    assert [r["summary"] for r in items] == ["Milch", "Senf", "Mehl"]

    # the waiting second "Mehl" takes over once the first one is gone
    await store.delete_shopping_item("app-1")
    await shopping_sync.sync_shopping(hass, store, TARGET)
    assert [(r["summary"], r["status"]) for r in items][-1] == ("Mehl", "needs_action") and len(items) == 3

    # ticked long ago, deleted in the app, but put on the list again over there: it comes back
    await store.delete_shopping_item("todo-u0")
    items[0]["status"] = "needs_action"
    assert await shopping_sync.sync_shopping(hass, store, TARGET) == 1
    assert not (await _by_name(store))["Milch"]["deleted"]

    # a record that vanished without being deleted removes nothing
    del (await store._ensure())["shopping"]["todo-u0"]
    await shopping_sync.sync_shopping(hass, store, TARGET)
    await shopping_sync.sync_shopping(hass, store, TARGET)
    assert items[0]["summary"] == "Milch" and "Milch" not in await _by_name(store)
    items[0]["status"] = "completed"
    await shopping_sync.sync_shopping(hass, store, TARGET)
    items[0]["status"] = "needs_action"
    assert await shopping_sync.sync_shopping(hass, store, TARGET) == 1

    # removed over there: goes in the app too
    del items[0]
    await shopping_sync.sync_shopping(hass, store, TARGET)
    assert (await _by_name(store))["Milch"]["deleted"]


async def test_only_a_readable_foreign_list_is_synced(hass: HomeAssistant) -> None:
    assert not shopping_sync.usable(hass, None) and not shopping_sync.usable(hass, TARGET)
    hass.states.async_set(TARGET, "unavailable")
    assert not shopping_sync.usable(hass, TARGET)


def _account(stamp: str, title: str = "Suppe") -> AsyncMock:
    client = AsyncMock()
    client.language = "de-DE"
    client.list_own_recipes.return_value = {"recipes": [{"id": 5, "lastUpdated": stamp}], "total": 1}
    client.get_own_recipe.return_value = {
        "name": title, "servingSizes": [{"amount": 4, "isDefault": True, "preparationTime": 10, "readyInTime": 20,
                                         "ingredientGroups": [{"name": "", "ingredients": [{"name": "Kartoffeln"}]}],
                                         "steps": [{"description": "Kochen."}]}]}
    client.list_custom_lists.return_value = []
    client.list_recipes_in_list.return_value = {"bookmarks": [], "totalPage": 1}
    return client


async def test_a_change_in_the_account_reaches_the_app_unless_the_app_is_newer(hass: HomeAssistant) -> None:
    store = KitchenStore(hass, "s2")
    assert await lidl_export.refresh_from_lidl(_account("2026-12-12T10:00:00Z"), store) == 1  # new one
    assert await lidl_export.refresh_from_lidl(_account("2026-12-12T10:00:00Z"), store) == 0
    assert await lidl_export.refresh_from_lidl(_account("2030-01-01T10:00:00Z", "Neu"), store) == 1
    rec = (await store._ensure())["recipes"]["5"]
    assert rec["name"] == "Neu"
    rec["updatedAtMs"] += 1000  # edited in the app, not yet written
    assert await lidl_export.refresh_from_lidl(_account("2026-12-13T10:00:00Z", "Alt"), store) == 0
    assert (await store._ensure())["recipes"]["5"]["name"] == "Neu"
    (await store._ensure())["lidl_removed"] = [5]
    assert await lidl_export.refresh_from_lidl(_account("2031-01-01T10:00:00Z"), store) == 0
    broken = _account("x")
    broken.list_own_recipes.return_value = {"recipes": [{"id": 6, "lastUpdated": "x"}, {}], "total": 2}
    broken.get_own_recipe.side_effect = TimeoutError
    assert await lidl_export.refresh_from_lidl(broken, store) == 0
    broken.get_own_recipe.side_effect = None
    broken.get_own_recipe.return_value = {"name": "leer"}
    assert await lidl_export.refresh_from_lidl(broken, store) == 0


async def test_run_after_the_firebase_sync(hass: HomeAssistant) -> None:
    entry: Any = type("E", (), {"options": {"shopping_list": TARGET}, "data": {}})()
    store = KitchenStore(hass, "s3")
    _todo(hass, ("Milch", "needs_action"))
    assert await auto_sync.run(hass, entry, _account("2026-12-12T10:00:00Z"), store, 1) >= 2
    with patch.object(shopping_sync, "sync_shopping", AsyncMock(side_effect=HomeAssistantError)), \
            patch.object(lidl_export, "refresh_from_lidl", AsyncMock(side_effect=TimeoutError)):
        assert await auto_sync.run(hass, entry, _account("x"), store, 2) == 0
