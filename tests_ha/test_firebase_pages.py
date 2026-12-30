"""H027: a pull with several pages arrives completely, or is asked for again."""
from __future__ import annotations

from typing import Any

import pytest

from homeassistant.core import HomeAssistant

from custom_components.monsieur_cuisine_cloud import firebase_sync
from custom_components.monsieur_cuisine_cloud.firebase_sync import FirebaseSyncAdapter, FirebaseSyncError
from custom_components.monsieur_cuisine_cloud.kitchen_store import KitchenStore, LocalMcClient

from .test_firebase_sync import _FakeResp, _FakeSession

URL = "https://demo.cloudfunctions.net/haSyncDelta"
BEFORE = 1_900_000_000_000
NOW = 2_000_000_000_000


def _page(
    first: int = 0, last: int = 0, *, cursor: str | None = None, more: bool | None = None,
    mode: str = "local_primary", **rows: Any,
) -> _FakeResp:
    recipes = [{"id": f"r{i}", "title": f"Recipe {i}", "updatedAtMs": BEFORE + i} for i in range(first, last)]
    return _FakeResp(200, {
        "serverTimeMs": NOW, "syncMode": mode, "accepted": {},
        "pull": {"recipes": recipes, **rows, "hasMore": bool(cursor) if more is None else more, "cursor": cursor},
    })


def _adapter(session: _FakeSession) -> FirebaseSyncAdapter:
    return FirebaseSyncAdapter(session, URL, "hh.conn.secret")  # type: ignore[arg-type]


async def test_every_page_arrives_and_is_asked_for_with_its_cursor(hass: HomeAssistant) -> None:
    store = KitchenStore(hass, "pages")
    await LocalMcClient(store).create_recipe({"title": "Own"})
    # The list comes on the first page, its recipes only on the last one.
    lists = [{"id": "l1", "name": "All", "recipeIds": ["r0", "r449"], "updatedAtMs": BEFORE}]
    session = _FakeSession([
        _page(0, 200, cursor="c1", lists=lists), _page(200, 400, cursor="c2"), _page(400, 450),
    ])

    result = await _adapter(session).sync(store)

    assert result["pulled"]["recipes"] == 450
    data = await store._ensure()
    assert len(data["recipes"]) == 451
    ids = data["firebase_sync"]["id_map"]["recipes"]
    pulled_list = next(row for row in data["lists"].values() if row.get("firebaseId") == "l1")
    assert pulled_list["items"] == [ids["r0"], ids["r449"]]
    assert "push" in session.calls[0]["json"]
    assert [call["json"] for call in session.calls[1:]] == [
        {"sinceMs": 0, "cursor": "c1"}, {"sinceMs": 0, "cursor": "c2"},
    ]
    assert data["firebase_sync"]["last_sync_ms"] == NOW


@pytest.mark.parametrize("answers", [
    [_page(0, 2, cursor="c1"), _FakeResp(500, {"error": "internal"})],
    [_page(0, 2, cursor="c1"), _FakeResp(200, {"serverTimeMs": NOW})],
    [_page(0, 2, cursor="c1"), _page(2, 4, cursor="c1")],
    [_page(0, 2, more=True)],
])
async def test_a_broken_page_changes_nothing_and_the_next_sync_starts_over(
    hass: HomeAssistant, answers: list[_FakeResp],
) -> None:
    store = KitchenStore(hass, "broken")
    data = await store._ensure()
    data["firebase_sync"]["last_sync_ms"] = BEFORE
    with pytest.raises(FirebaseSyncError):
        await _adapter(_FakeSession(answers)).sync(store)
    assert data["recipes"] == {}
    assert data["firebase_sync"]["last_sync_ms"] == BEFORE

    session = _FakeSession([_page(0, 2, cursor="c1"), _page(2, 4)])
    await _adapter(session).sync(store)
    assert [call["json"]["sinceMs"] for call in session.calls] == [
        BEFORE - firebase_sync.LOOK_BACK_MS] * 2
    assert len(data["recipes"]) == 4


async def test_a_pull_without_end_stops(hass: HomeAssistant, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(firebase_sync, "MAX_PULL_PAGES", 3)
    session = _FakeSession([_page(cursor=f"c{i}") for i in range(10)])
    with pytest.raises(FirebaseSyncError):
        await _adapter(session).sync(KitchenStore(hass, "endless"))
    assert len(session.calls) == 4


@pytest.mark.parametrize("mode", ["local_primary", "cloud_primary"])
async def test_the_first_sync_after_the_update_fills_the_gaps_once(hass: HomeAssistant, mode: str) -> None:
    store = KitchenStore(hass, f"gaps_{mode}")
    data = await store._ensure()
    del data["firebase_sync"]["all_pages_read"]  # written by 2.11.0 or older
    data["firebase_sync"]["last_sync_ms"] = BEFORE + 1000
    data["firebase_sync"]["id_map"]["recipes"].update({"r0": 1, "r1": 2})
    data["firebase_sync"]["id_map"]["lists"]["l1"] = 5
    data["recipes"].update({
        "1": {"id": 1, "title": "Same age", "firebaseId": "r0", "updatedAtMs": BEFORE},
        "2": {"id": 2, "title": "Newer here", "firebaseId": "r1", "updatedAtMs": BEFORE + 500},
    })
    # The older version dropped r2 from the list, because r2 had not arrived.
    data["lists"]["5"] = {"id": 5, "name": "All", "firebaseId": "l1", "items": [1], "updatedAtMs": BEFORE}
    lists = [{"id": "l1", "name": "All", "recipeIds": ["r0", "r2"], "updatedAtMs": BEFORE}]
    session = _FakeSession([_page(0, 2, cursor="c1", mode=mode, lists=lists), _page(2, 3, mode=mode), _page(mode=mode)])

    await _adapter(session).sync(store)

    assert [call["json"]["sinceMs"] for call in session.calls] == [0, 0]
    assert all("push" not in call["json"] for call in session.calls)
    assert data["recipes"]["1"]["title"] == "Same age"
    assert data["recipes"]["2"]["title"] == "Newer here"
    missing = data["firebase_sync"]["id_map"]["recipes"]["r2"]
    assert data["recipes"][str(missing)]["title"] == "Recipe 2"
    assert data["lists"]["5"]["items"] == [1, missing]

    await _adapter(session).sync(store)
    assert session.calls[-1]["json"]["sinceMs"] == NOW - firebase_sync.PULL_OVERLAP_MS
