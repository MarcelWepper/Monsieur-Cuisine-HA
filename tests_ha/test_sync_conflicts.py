"""H028: the sync with IHateCooking loses no change and mixes up no entries."""
from __future__ import annotations

from collections.abc import Callable, Iterator
import copy
from datetime import date
from typing import Any
from unittest.mock import patch

import pytest

from homeassistant.core import HomeAssistant

from custom_components.monsieur_cuisine_cloud import firebase_sync, kitchen_store, lidl_export
from custom_components.monsieur_cuisine_cloud.firebase_sync import FirebaseSyncAdapter
from custom_components.monsieur_cuisine_cloud.kitchen_store import KitchenStore, LocalMcClient

from .test_firebase_sync import _FakeResp
from .test_lidl_export_ha import _STORED

START = 1_900_000_000_000
MINUTE = 60_000


class _Backend:
    """The rules of IHateCooking's ``executeHaSyncDelta``, with a clock that the test moves."""

    def __init__(self) -> None:
        self.now = START
        self.mode = "local_primary"
        self.docs: dict[str, dict[str, dict[str, Any]]] = {
            key: {} for key in ("recipes", "lists", "planner", "shopping", "notes", "history")}
        self.requests: list[dict[str, Any]] = []
        self.before_answer: Callable[[], None] = lambda: None

    def post(self, url: str, *, json: Any = None, headers: Any = None, timeout: Any = None) -> _FakeResp:
        body = copy.deepcopy(json)
        self.requests.append(body)
        self.before_answer()
        for kind, rows in body.get("push", {}).items():
            for row in rows:
                doc_id = row.get("id") or f"{row['recipeId']}_owner"
                known = self.docs[kind].get(doc_id)
                if known is None or row["updatedAtMs"] >= known["updatedAtMs"]:
                    self.docs[kind][doc_id] = {
                        **(known or {}), **row, "updatedAtMs": max(row["updatedAtMs"], self.now)}
        pull = {kind: [{"id": doc_id, **copy.deepcopy(doc)} for doc_id, doc in docs.items()
                       if doc.get("updatedAtMs", 0) > body["sinceMs"]] for kind, docs in self.docs.items()}
        return _FakeResp(200, {"serverTimeMs": self.now, "syncMode": self.mode, "accepted": {},
                               "pull": {**pull, "hasMore": False, "cursor": None}})

    async def sync(self, store: KitchenStore, times: int = 1) -> dict[str, Any]:
        for _ in range(times):
            self.now += 2 * MINUTE
            adapter = FirebaseSyncAdapter(
                self, "https://demo.cloudfunctions.net/haSyncDelta", "hh.conn.secret")  # type: ignore[arg-type]
            result = await adapter.sync(store)
        return result

    def change(self, kind: str, doc_id: str, at: int | None = None, **fields: Any) -> None:
        self.docs[kind].setdefault(doc_id, {}).update(fields, updatedAtMs=at or self.now)


@pytest.fixture
def backend() -> Iterator[_Backend]:
    cloud = _Backend()
    with (patch.object(firebase_sync, "_now_ms", lambda: cloud.now),
          patch.object(kitchen_store, "_now_ms", lambda: cloud.now),
          patch.object(lidl_export, "_now_ms", lambda: cloud.now)):
        yield cloud


@pytest.mark.parametrize("deleted", [False, True])
async def test_the_newer_app_change_wins_when_both_sides_changed(
    hass: HomeAssistant, backend: _Backend, deleted: bool,
) -> None:
    store = KitchenStore(hass, "both")
    client = LocalMcClient(store)
    await store.upsert_shopping_item("milk", name="Milk", amount="1")
    recipe = await client.create_recipe({"title": "Old"})
    listed = (await client.create_custom_list("Old"))["created_list"]["id"]
    planned = await client.plan_recipe(recipe["id"], date(2026, 12, 20))
    await store.set_note(recipe["id"], note="old")
    await backend.sync(store)
    doc = {kind: next(iter(backend.docs[kind])) for kind in ("recipes", "lists", "planner", "notes")}

    backend.now += 1000
    await store.upsert_shopping_item("milk", name="Milk", amount="2")
    await client.update_recipe(recipe["id"], {"title": "Home Assistant"})
    await client.rename_custom_list(listed, "Home Assistant")
    await client.change_planned([{"id": planned["id"], "plannedTime": "2026-12-21 00:00:00"}])
    await store.set_note(recipe["id"], note="ha")
    backend.now += 1000
    backend.change("shopping", "milk", amount="5", deleted=deleted)
    backend.change("notes", doc["notes"], note="app")
    backend.change("lists", doc["lists"], name="App", deleted=deleted)
    backend.change("planner", doc["planner"], day="2026-12-22", deleted=deleted)
    if not deleted:
        backend.change("recipes", doc["recipes"], title="App")
    await backend.sync(store, 3)

    data = await store._ensure()
    assert (data["shopping"]["milk"]["amount"], data["shopping"]["milk"]["deleted"]) == ("5", deleted)
    assert data["notes"][str(recipe["id"])]["note"] == "app"
    if deleted:
        assert str(listed) not in data["lists"]
        assert data["planner"] == []
    else:
        assert data["lists"][str(listed)]["name"] == "App"
        assert [row["plannedTime"][:10] for row in data["planner"]] == ["2026-12-22"]
        assert data["recipes"][str(recipe["id"])]["title"] == "App"


async def test_the_newer_change_in_home_assistant_wins(hass: HomeAssistant, backend: _Backend) -> None:
    store = KitchenStore(hass, "ha_wins")
    await store.upsert_shopping_item("milk", name="Milk", amount="1")
    await backend.sync(store)
    backend.now += 1000
    backend.change("shopping", "milk", amount="5")
    backend.now += 1000
    await store.upsert_shopping_item("milk", name="Milk", amount="2")
    await backend.sync(store, 3)
    assert backend.docs["shopping"]["milk"]["amount"] == "2"
    assert (await store.list_shopping())[0]["amount"] == "2"


async def test_changes_made_during_a_sync_are_sent_by_the_next_one(hass: HomeAssistant, backend: _Backend) -> None:
    store = KitchenStore(hass, "during")
    client = LocalMcClient(store)
    await store.upsert_shopping_item("milk", name="Milk")
    recipe = await client.create_recipe({"title": "Soup"})
    await backend.sync(store)

    await store.upsert_shopping_item("milk", name="Milk", amount="1")
    real = FirebaseSyncAdapter._post_delta

    async def slow(self: FirebaseSyncAdapter, body: dict[str, Any]) -> dict[str, Any]:
        backend.now += 200
        await store.set_shopping_checked("milk", True)
        await store.upsert_shopping_item("butter", name="Butter")
        await client.delete_recipe(recipe["id"])
        backend.now += 200
        return await real(self, body)

    with patch.object(FirebaseSyncAdapter, "_post_delta", slow):
        await backend.sync(store)
    assert "butter" not in backend.docs["shopping"]
    await backend.sync(store)

    assert backend.docs["shopping"]["milk"]["checked"] is True
    assert "butter" in backend.docs["shopping"]
    assert backend.docs["recipes"][recipe["firebaseId"]]["deleted"] is True
    assert (await store._ensure())["recipes"] == {}
    await backend.sync(store)
    assert "push" not in backend.requests[-1]


async def test_a_change_sent_late_by_the_app_arrives(hass: HomeAssistant, backend: _Backend) -> None:
    store = KitchenStore(hass, "late")
    for name in ("milk", "eggs"):
        await store.upsert_shopping_item(name, name=name)
    await backend.sync(store)
    ticked_at = backend.now + 1000
    await backend.sync(store, 5)

    backend.change("shopping", "milk", at=ticked_at, checked=True)  # ten minutes without a network
    await backend.sync(store)
    assert (await store._ensure())["shopping"]["milk"]["checked"] is True

    backend.now += 6 * 60 * MINUTE
    backend.change("shopping", "eggs", at=ticked_at, checked=True)  # the app was closed for six hours
    await backend.sync(store)
    assert (await store._ensure())["shopping"]["eggs"]["checked"] is True
    await backend.sync(store)
    assert backend.requests[-1]["sinceMs"] == backend.now - 2 * MINUTE - firebase_sync.PULL_OVERLAP_MS


@pytest.mark.parametrize("mode", ["local_primary", "cloud_primary"])
async def test_repeated_entries_change_nothing(hass: HomeAssistant, backend: _Backend, mode: str) -> None:
    backend.mode = mode
    backend.change("recipes", "app-1", title="Soup")
    backend.change("planner", "plan-1", day="2026-12-20", recipeId="app-1")
    store = KitchenStore(hass, f"repeat_{mode}")
    await store.upsert_shopping_item("milk", name="Milk")
    await store.set_note("app-1", note="good")
    await backend.sync(store)
    backend.change("recipes", "app-1", deleted=True)
    await backend.sync(store)
    settled = copy.deepcopy(await store._ensure())
    assert settled["recipes"] == {} and settled["planner"] == []

    result = await backend.sync(store)
    assert backend.requests[-1]["sinceMs"] < START  # the entries were in the answer again
    assert "push" not in backend.requests[-1]
    assert set(result["pulled"].values()) == {0}
    now = await store._ensure()
    assert all(now[kind] == settled[kind] for kind in ("recipes", "lists", "planner", "shopping", "notes"))


async def test_a_new_installation_overwrites_nothing(hass: HomeAssistant, backend: _Backend) -> None:
    # The first installation ran an older version, which named shared entries by their local number.
    backend.change("recipes", "1000", title="Grandma's cake", remoteRefs={"haRecipeId": 1000})
    backend.change("recipes", "app-1", title="From the app")
    backend.change("recipes", "app-2", title="Old number", remoteRefs={"haRecipeId": 1001})
    backend.change("lists", "1002", name="Baking", recipeIds=["1000"])
    backend.change("planner", "1003", day="2026-12-20", recipeId="1000")
    store = KitchenStore(hass, "again")
    client = LocalMcClient(store)

    before_connecting = await client.create_recipe({"title": "New, before connecting"})
    await client.create_custom_list("New list")
    await client.plan_recipe(before_connecting["id"], date(2026, 12, 21))
    await backend.sync(store)
    backend.now += 1000
    await client.create_recipe({"title": "New, after connecting"})
    await backend.sync(store, 2)

    titles = ["From the app", "Grandma's cake", "New, after connecting", "New, before connecting", "Old number"]
    data = await store._ensure()
    assert sorted(doc["title"] for doc in backend.docs["recipes"].values()) == titles
    assert sorted(rec["title"] for rec in data["recipes"].values()) == titles
    assert sorted(doc["name"] for doc in backend.docs["lists"].values()) == ["Baking", "New list"]
    assert backend.docs["planner"]["1003"]["recipeId"] == "1000"
    assert len(backend.docs["planner"]) == len(data["planner"]) == 2
    baking = next(row for row in data["lists"].values() if row["name"] == "Baking")
    assert [data["recipes"][str(rid)]["title"] for rid in baking["items"]] == ["Grandma's cake"]


async def test_recipes_of_an_older_version_keep_their_shared_number(hass: HomeAssistant, backend: _Backend) -> None:
    store = KitchenStore(hass, "older")
    data = await store._ensure()
    data["recipes"]["1000"] = {"id": 1000, "title": "Soup", "updatedAtMs": backend.now}
    await backend.sync(store, 2)
    assert list(backend.docs["recipes"]) == ["1000"]
    assert list(data["recipes"]) == ["1000"]


async def test_notes_use_the_apps_recipe_id(hass: HomeAssistant, backend: _Backend) -> None:
    backend.change("recipes", "app-1", title="Soup")
    store = KitchenStore(hass, "notes")
    await backend.sync(store)
    data = await store._ensure()
    key, recipe = next(iter(data["recipes"].items()))
    recipe["remote"] = {"provider": "lidl", "recipe_id": 555}
    data["notes"]["555"] = {"note": "from an older version", "rating": 3, "updatedAtMs": START}

    assert (await store.get_note(555))["rating"] == 3
    backend.now += 1000
    await store.set_note(555, rating=5)
    await backend.sync(store)
    assert [(doc["recipeId"], doc["rating"], doc["note"]) for doc in backend.docs["notes"].values()] == [
        ("app-1", 5, "from an older version")]
    assert list(data["notes"]) == [key]


async def test_a_recipe_saved_here_is_not_written_back_to_the_account(hass: HomeAssistant, backend: _Backend) -> None:
    store = KitchenStore(hass, "saved")
    await lidl_export.remember(store, {**_STORED, "id": 900})
    await backend.sync(store)
    assert not lidl_export.is_due((await store._ensure())["recipes"]["900"])
