"""H031: one odd recipe, text or account no longer holds up the others."""
from __future__ import annotations

from collections.abc import Iterator
from types import SimpleNamespace
from typing import Any
from unittest.mock import AsyncMock, patch

import pytest
from homeassistant.core import HomeAssistant

from custom_components.monsieur_cuisine_cloud import chat_relay, cooking_panel, firebase_sync, lidl_export
from custom_components.monsieur_cuisine_cloud.coordinator import McAccountCoordinator
from custom_components.monsieur_cuisine_cloud.firebase_sync import FirebaseRejectedError, FirebaseSyncError
from custom_components.monsieur_cuisine_cloud.kitchen_store import KitchenStore, LocalMcClient
from custom_components.monsieur_cuisine_cloud.mcbridge.payload import clip

from .test_firebase_sync import _FakeResp
from .test_lidl_export_ha import _STORED, _client
from .test_sync_conflicts import START, _Backend, backend  # noqa: F401

HOUR = 3_600_000
SOUP = "\U0001F372"


@pytest.fixture
def lidl_clock() -> Iterator[SimpleNamespace]:
    clock = SimpleNamespace(now=START)
    with patch.object(lidl_export, "_now_ms", lambda: clock.now), \
            patch.object(lidl_export, "default_cover", return_value={"details": b"d", "thumbnail": b"t"}):
        yield clock


async def _app_recipes(store: KitchenStore, count: int) -> dict[str, Any]:
    data = await store._ensure()
    for number in range(count):
        data["recipes"][str(number)] = {**_STORED, "id": number, "firebaseId": f"app{number}", "updatedAtMs": START}
    return data["recipes"]


def _account() -> AsyncMock:
    numbers = iter(range(900, 999))
    client = _client()
    client.create_recipe.side_effect = lambda payload: {"id": next(numbers)}
    client.upload_cover.return_value = 5
    return client


async def test_the_recipe_someone_waits_for_goes_first_and_alone(hass: HomeAssistant, lidl_clock: Any) -> None:
    store, client = KitchenStore(hass, "wanted"), _account()
    recipes = await _app_recipes(store, 6)
    recipes["5"].update(lidlExportFailures=3, lidlExportRevision=lidl_export.REVISION, lidlExportRetryMs=START + HOUR)
    account = SimpleNamespace(async_refresh=lambda: lidl_export.export_to_lidl(hass, client, store))
    entry: Any = SimpleNamespace(entry_id="e", runtime_data={"store": store, "account": account})
    with patch("custom_components.monsieur_cuisine_cloud.recipe_panel.account_allowed", return_value=True):
        assert await chat_relay._linked_recipe_for_app(
            hass, entry, None, {"firebaseRecipeId": "app5"}) == "900"  # type: ignore[arg-type]
        assert client.create_recipe.await_count == 1
        await chat_relay._linked_recipe_for_app(hass, entry, None, {"firebaseRecipeId": "app5"})  # type: ignore[arg-type]
        assert client.create_recipe.await_count == 1, "already there: nobody waits for the others"
    assert store.export_first is None
    assert await lidl_export.export_to_lidl(hass, client, store) == 3


async def test_a_failing_export_pauses_longer_each_time_but_never_stops(hass: HomeAssistant, lidl_clock: Any) -> None:
    store, client = KitchenStore(hass, "pause"), _account()
    client.create_recipe.side_effect = TimeoutError
    recipes = await _app_recipes(store, 1)
    for _ in range(5):
        await lidl_export.export_to_lidl(hass, client, store)
    assert client.create_recipe.await_count == 3
    for hours in (1, 2, 4, 8, 16, 24, 24):
        tries = client.create_recipe.await_count
        lidl_clock.now += hours * HOUR - 1
        await lidl_export.export_to_lidl(hass, client, store)
        assert client.create_recipe.await_count == tries
        lidl_clock.now += 1
        await lidl_export.export_to_lidl(hass, client, store)
        assert client.create_recipe.await_count == tries + 1
    client.create_recipe.side_effect = lambda payload: {"id": 900}
    lidl_clock.now += 24 * HOUR
    assert await lidl_export.export_to_lidl(hass, client, store) == 1
    assert recipes["0"]["lidlExportFailures"] == 0


async def test_a_pausing_recipe_keeps_the_change_from_the_app(hass: HomeAssistant, lidl_clock: Any) -> None:
    store, client = KitchenStore(hass, "keep"), _account()
    recipes = await _app_recipes(store, 1)
    recipes["0"].update(remote={"provider": "lidl", "recipe_id": 900}, lidlExportedMs=1, lidlSeenUpdated="a",
                        lidlExportFailures=3, lidlExportRevision=lidl_export.REVISION, lidlExportRetryMs=START + HOUR)
    client.list_own_recipes.return_value = {"recipes": [{"id": 900, "lastUpdated": "2026-01-01T00:00:00Z"}], "total": 1}
    assert await lidl_export.refresh_from_lidl(client, store) == 0
    client.get_own_recipe.assert_not_awaited()
    assert await lidl_export._label(store, 900, ["Suppen"])
    assert lidl_export.is_waiting(recipes["0"])


@pytest.mark.parametrize("unreadable", [False, True])
async def test_empty_and_unreadable_drafts_do_not_hold_up_the_others(
    hass: HomeAssistant, lidl_clock: Any, unreadable: bool,
) -> None:
    def read(recipe_id: int) -> dict[str, Any]:
        if recipe_id == 9 or recipe_id in filled:
            return {**_STORED, "id": recipe_id}
        if unreadable:
            raise TimeoutError
        return {"id": recipe_id, "name": "leer"}

    filled: set[int] = set()
    store, client = KitchenStore(hass, "drafts"), _client()
    rows = [{"id": number, "lastUpdated": "a"} for number in (1, 2, 3, 9)]
    client.list_own_recipes.return_value = {"recipes": rows, "total": 4}
    client.get_own_recipe.side_effect = read
    assert [await lidl_export.refresh_from_lidl(client, store) for _ in range(3)] == [0, 1, 0]
    assert client.get_own_recipe.await_count == 4, "a skipped draft is not read with every poll"

    filled.add(1)
    rows[0]["lastUpdated"] = "b"
    assert await lidl_export.refresh_from_lidl(client, store) == 1, "a filled draft is taken over at once"
    filled.add(2)
    lidl_clock.now += HOUR
    assert await lidl_export.refresh_from_lidl(client, store) == 1, "and any other is looked at again later"
    del rows[2]
    await lidl_export.refresh_from_lidl(client, store)
    assert (await store._ensure())["lidl_skipped"] == {}


def test_clip_counts_like_the_backend() -> None:
    assert clip("abc", 3) == "abc" and clip("abcd", 3) == "abc"
    assert clip(SOUP * 3, 6) == SOUP * 3
    assert clip("a" + SOUP * 3, 6) == "a" + SOUP * 2, "never half an emoji"


async def test_long_texts_with_emoji_fit_the_backend(hass: HomeAssistant) -> None:
    long = SOUP * 3000
    store = KitchenStore(hass, "long")
    size = {**_STORED["servingSizes"][0], "steps": [{"description": long}],
            "ingredientGroups": [{"name": long, "ingredients": [{"name": long, "amount": long, "unit": long}]}]}
    data = await store._ensure()
    data["recipes"]["1"] = {"id": 1, "name": long, "description": long, "tags": [long], "servingSizes": [size],
                            "firebaseCollections": [long], "firebaseCategory": long, "updatedAtMs": START}
    data["lists"]["2"] = {"id": 2, "name": long, "items": [1], "updatedAtMs": START}
    data["planner"].append({"id": 3, "recipeId": 1, "plannedTime": "2030-01-01 00:00:00", "updatedAtMs": START})
    data["shopping"]["4"] = {"id": "4", "name": long, "amount": long, "unit": long, "category": long, "updatedAtMs": START}
    data["notes"]["1"] = {"note": long, "updatedAtMs": START}
    data["history"].append({"recipe_id": 1, "title": long, "cooked_at": START})
    adapter = firebase_sync.FirebaseSyncAdapter(
        None, "https://demo.cloudfunctions.net/haSyncDelta", "hh.conn.secret")  # type: ignore[arg-type]
    sent, _ = adapter._collect_push(data, 0, START)

    def units(text: str) -> int:
        return len(text.encode("utf-16-le")) // 2

    recipe, item = sent["recipes"][0], sent["shopping"][0]
    ingredient = recipe["ingredients"][0]
    assert [units(text) for text in (
        recipe["title"], recipe["summary"], recipe["steps"][0]["text"], recipe["tags"][0], recipe["collections"][0],
        recipe["category"], ingredient["name"], ingredient["amount"], ingredient["unit"], ingredient["group"],
        sent["lists"][0]["name"], sent["planner"][0]["recipeTitle"], item["name"], item["amount"], item["unit"],
        item["category"], sent["notes"][0]["note"], sent["history"][0]["title"],
    )] == [200, 1000, 2000, 50, 60, 100, 200, 40, 40, 100, 100, 200, 200, 40, 40, 80, 2000, 200]


async def test_a_refused_sync_is_reported_once(
    hass: HomeAssistant, config_entry: Any, caplog: pytest.LogCaptureFixture,
) -> None:
    session: Any = SimpleNamespace(post=lambda *_, **__: _FakeResp(400, {"error": "invalid_payload"}))
    adapter = firebase_sync.FirebaseSyncAdapter(
        session, "https://demo.cloudfunctions.net/haSyncDelta", "hh.conn.secret")
    with pytest.raises(FirebaseRejectedError):
        await adapter.sync(KitchenStore(hass, "refused"))

    config_entry.add_to_hass(hass)
    hass.config_entries.async_update_entry(config_entry, options={
        "firebase_sync_url": "https://demo.cloudfunctions.net/haSyncDelta", "firebase_connector_token": "hh.conn.secret"})
    store = KitchenStore(hass, "refused")
    config_entry.runtime_data = {"store": store}
    account = McAccountCoordinator(hass, config_entry, LocalMcClient(store))  # type: ignore[arg-type]
    answers = [FirebaseRejectedError("400"), FirebaseRejectedError("400"), FirebaseSyncError("offline")]
    with patch.object(firebase_sync, "sync_with_firebase", AsyncMock(side_effect=answers)):
        for _ in range(3):
            await account._async_update_data()
    assert caplog.text.count("refused the sync") == 1


async def test_the_app_only_gets_the_smart_of_its_account(hass: HomeAssistant) -> None:
    ids = {"mine": "sensor.mine", "other": "sensor.other"}
    runtimes = {name: {"coordinator": SimpleNamespace(data={"devices": {name: {}}})} for name in ids}
    registry = SimpleNamespace(
        async_get_entity_id=lambda domain, platform, unique: ids.get(unique.removesuffix("_kitchen_status")),
        async_get=lambda entity: None)
    hass.states.async_set("sensor.other", "running")
    with patch.object(cooking_panel, "loaded_runtimes", return_value=runtimes), \
            patch.object(cooking_panel.er, "async_get", return_value=registry):
        assert cooking_panel.is_cooking(hass) and cooking_panel.is_cooking(hass, "other")
        assert not cooking_panel.is_cooking(hass, "mine")
        assert cooking_panel.cooking_details(hass, "mine") is None
        assert cooking_panel.cooking_details(hass, "other") == {"state": "running"}


@pytest.mark.parametrize("without", [{}, {"recipeId": ""}, {"recipeId": None}])
async def test_free_text_in_the_planner_stays_in_the_app(
    hass: HomeAssistant, backend: _Backend, without: dict[str, Any],  # noqa: F811
) -> None:
    store = KitchenStore(hass, "free")
    client = LocalMcClient(store)
    await backend.sync(store)
    backend.now += 1000
    backend.change("recipes", "soup", title="Soup")
    backend.change("planner", "recipe", day="2030-03-20", recipeId="soup", recipeTitle="Soup")
    backend.change("planner", "free", day="2030-03-20", recipeTitle="Fish", **without)
    await backend.sync(store)
    rows = (await client.get_weekly_planner("2030-03-01", "2030-03-31"))["weeklyPlanner"]
    assert [row["recipe"]["name"] for row in rows] == ["Soup"]

    backend.now += 1000
    del backend.docs["planner"]["recipe"]["recipeId"]
    backend.change("planner", "recipe", recipeTitle="Eating out", **without)
    await backend.sync(store, 2)
    assert (await client.get_weekly_planner("2030-03-01", "2030-03-31"))["weeklyPlanner"] == []
    assert backend.docs["planner"]["recipe"]["recipeTitle"] == "Eating out"
    assert not backend.docs["planner"]["recipe"].get("deleted"), "Home Assistant deletes nothing in the app"
