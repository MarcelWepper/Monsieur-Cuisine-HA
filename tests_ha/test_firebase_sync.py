"""Home Assistant harness tests for FirebaseSyncAdapter, options, coordinator, service & diagnostics redaction."""
from __future__ import annotations

from datetime import date
from types import SimpleNamespace
from typing import Any
from unittest.mock import AsyncMock, patch

import aiohttp
import pytest

from homeassistant.auth.permissions import PolicyPermissions
from homeassistant.core import Context, HomeAssistant
from homeassistant.data_entry_flow import FlowResultType
from homeassistant.exceptions import HomeAssistantError, Unauthorized
from homeassistant.setup import async_setup_component
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.monsieur_cuisine_cloud.const import (
    CONF_FIREBASE_TOKEN,
    CONF_FIREBASE_URL,
    CONF_MODE,
    CONF_REGION,
    CONF_RELAY_AGENT,
    CONF_RELAY_ENABLED,
    CONF_RELAY_USER,
    CONF_SYNC_MODE,
    DOMAIN,
    MODE_LIDL,
    MODE_LOCAL,
    SERVICE_SYNC_FIREBASE,
    SYNC_MODE_LIDL_PRIMARY,
    SYNC_MODE_LOCAL_ONLY,
    SYNC_MODE_LOCAL_PRIMARY,
)
from custom_components.monsieur_cuisine_cloud.diagnostics import async_get_config_entry_diagnostics
from custom_components.monsieur_cuisine_cloud.firebase_sync import (
    FirebaseAuthError,
    FirebaseSyncAdapter,
    FirebaseSyncError,
    _clamp_int,
    _parse_timestamp_ms,
    firebase_recipe_to_ha,
    ha_recipe_to_firebase,
    sync_with_firebase,
    validate_connector_token,
    validate_sync_url,
)
from custom_components.monsieur_cuisine_cloud.kitchen_store import KitchenStore, LocalMcClient
from custom_components.monsieur_cuisine_cloud.mcbridge.client import McApiError


class _FakeResp:
    def __init__(self, status: int, payload: Any, *, invalid_json: bool = False) -> None:
        self.status = status
        self._payload = payload
        self._invalid_json = invalid_json

    async def __aenter__(self) -> _FakeResp:
        return self

    async def __aexit__(self, *args: Any) -> None:
        return None

    async def json(self, content_type: Any = None) -> Any:
        if self._invalid_json:
            raise ValueError("bad json")
        return self._payload


class _FakeSession:
    def __init__(self, responses: list[Any]) -> None:
        self._responses = list(responses)
        self.calls: list[dict[str, Any]] = []

    def post(self, url: str, *, json: Any = None, headers: Any = None, timeout: Any = None) -> Any:
        self.calls.append({"url": url, "json": json, "headers": headers})
        nxt = self._responses.pop(0)
        if isinstance(nxt, Exception):
            raise nxt
        return nxt


async def test_validation_timestamp_and_mapper_edge_cases() -> None:
    assert validate_connector_token("hh.conn.sec")
    assert not validate_connector_token("bad")
    assert not validate_connector_token("hh.conn.")
    assert not validate_connector_token("hh .conn.sec")
    assert validate_sync_url("https://europe-west3-demo.cloudfunctions.net/haSyncDelta")
    assert validate_sync_url("http://localhost:5001/haSyncDelta")
    assert not validate_sync_url("http://example.com/haSyncDelta")
    assert not validate_sync_url("https://")
    assert not validate_sync_url("")
    assert not validate_sync_url("x" * 2001)

    assert _clamp_int("bad", 1, 10, 5) == 5
    assert _parse_timestamp_ms(True, 7) == 7
    assert _parse_timestamp_ms(0, 7) == 7
    assert _parse_timestamp_ms(1_700_000_000) == 1_700_000_000_000
    assert _parse_timestamp_ms("1700000000") == 1_700_000_000_000
    assert _parse_timestamp_ms("2026-12-13T12:00:00") > 0
    assert _parse_timestamp_ms("not-a-date", 9) == 9
    assert _parse_timestamp_ms("", 9) == 9
    assert _parse_timestamp_ms(None, 9) == 9

    with pytest.raises(ValueError):
        FirebaseSyncAdapter(_FakeSession([]), "http://bad.example/x", "a.b.c")  # type: ignore[arg-type]
    with pytest.raises(ValueError):
        FirebaseSyncAdapter(_FakeSession([]), "https://ok.example/x", "badtoken")  # type: ignore[arg-type]
    with pytest.raises(ValueError):
        ha_recipe_to_firebase({})

    # Flat ingredients fallback, Lidl passive ref, coverPath, category, visibility fallback
    rec = {
        "id": 77,
        "title": "   ",
        "complexity": {"id": 104},
        "remote": {"provider": "lidl", "recipe_id": 9999},
        "firebaseCategory": "Main",
        "firebaseCoverPath": "households/h1/covers/77.jpg",
        "firebaseVisibility": "invalid_vis",
        "servingSizes": [
            {
                "amount": 2,
                "ingredients": [
                    {"name": ""},
                    {"name": "Salz", "amount": "1", "unit": "Prise"},
                    None,
                ],
                "steps": [
                    {"title": "", "description": ""},
                    {"title": "Mix", "description": "Mix well", "mode": {"type": "customized", "deviceSettings": [{"time": 60, "temperature": 90, "speed": 3, "clockwise": True}]}},
                    None,
                ],
            }
        ],
        "description": "A simple soup.",
    }
    fb = ha_recipe_to_firebase(rec)
    assert fb["title"] == "Recipe 77"
    assert fb["difficulty"] == "hard"
    assert fb["source"] == "lidl"
    assert fb["remoteRefs"] == {"haRecipeId": 77, "lidlRecipeId": 9999}
    assert fb["visibility"] == "household"
    assert fb["category"] == "Main"
    assert fb["coverPath"] == "households/h1/covers/77.jpg"
    assert len(fb["ingredients"]) == 1
    assert fb["steps"][0]["reverse"] is False

    ha_back = firebase_recipe_to_ha(
        {
            "id": "fb-77",
            "title": "English Soup",
            "ingredients": [{"name": "Water", "amount": "500", "unit": "ml"}, {"name": ""}],
            "steps": [{"text": "Boil", "durationSec": 300, "tempC": 100, "speed": 1}, {"text": ""}],
            "category": "Soups",
            "coverPath": "households/h1/covers/77.jpg",
            "source": "photo_scan",
            "visibility": "friends",
            "tags": ["fast"],
        },
        local_id=77,
        existing={
            "languageLocale": "en-GB",
            "detailsImage": "local-cover.jpg",
            "thumbnail": "local-thumb.jpg",
            "remote": {"provider": "lidl", "recipe_id": 77},
            "nutrients": {"energy": 10},
        },
        language="en-US",
    )
    assert ha_back["firebaseSource"] == "photo_scan"
    assert ha_back["firebaseVisibility"] == "friends"
    assert ha_back["firebaseCategory"] == "Soups"
    assert ha_back["firebaseCoverPath"] == "households/h1/covers/77.jpg"
    assert ha_back["languageLocale"] == "en-GB"
    assert ha_back["remote"] == {"provider": "lidl", "recipe_id": 77}

    grouped = ha_recipe_to_firebase(
        {
            "id": 88,
            "servings": 2,
            "complexityId": 999,
            "firebaseSource": "friend",
            "firebaseVisibility": "link",
            "updatedAtMs": "2026-12-13T12:00:00Z",
            "tags": ["Quick", "quick"],
            "categories": [{"name": "Soup"}, {"name": "quick"}, "invalid"],
            "servingSizes": [
                {
                    "ingredientGroups": [
                        {
                            "name": "Sauce",
                            "ingredients": [
                                {"name": "Tomato", "amount": "2", "unit": "pcs"},
                                {"name": ""},
                                None,
                            ],
                        },
                        None,
                    ],
                    "steps": [
                        {
                            "title": "Stir",
                            "description": "until smooth",
                            "mode": {
                                "type": "blend",
                                "deviceSettings": [
                                    {"time": -1, "temperature": 300, "speed": 99, "clockwise": False}
                                ],
                            },
                        },
                        {"title": "", "description": ""},
                        {"title": "Serve", "description": "Serve"},
                    ],
                }
            ],
        }
    )
    assert grouped["ingredients"] == [
        {"amount": "2", "unit": "pcs", "name": "Tomato", "group": "Sauce"}
    ]
    assert grouped["steps"][0] == {
        "text": "Stir: until smooth",
        "mode": "blend",
        "durationSec": 0,
        "tempC": 250,
        "speed": 10,
        "reverse": True,
    }
    assert grouped["tags"] == ["Quick", "Soup"]
    assert grouped["source"] == "friend"
    assert grouped["visibility"] == "link"

    catalogue = ha_recipe_to_firebase(
        {
            "id": 89,
            "defaultServingSizeId": 2,
            "servingSizes": [
                {
                    "id": 1,
                    "amount": 4,
                    "ingredientGroups": [{"id": 1, "name": "Falsche Gruppe"}],
                    "ingredients": [{"name": "Falsche Zutat", "amount": "1"}],
                },
                {
                    "id": 2,
                    "amount": 2,
                    "ingredientGroups": [{"id": 7, "name": "Teig"}],
                    "ingredients": [
                        {"name": "Mehl", "amount": "200", "unit": "g", "ingredientGroupId": 7},
                        {"name": "Wasser", "amount": "100", "unit": "ml"},
                    ],
                },
            ],
        }
    )
    assert catalogue["servings"] == 2
    assert catalogue["ingredients"] == [
        {"amount": "200", "unit": "g", "name": "Mehl", "group": "Teig"},
        {"amount": "100", "unit": "ml", "name": "Wasser"},
    ]
    catalogue_round_trip = ha_recipe_to_firebase(
        firebase_recipe_to_ha(catalogue, local_id=89)
    )
    assert catalogue_round_trip["ingredients"] == [
        {"amount": "200", "unit": "g", "name": "Mehl", "group": "Teig"},
        {"amount": "100", "unit": "ml", "name": "Wasser", "group": "Zutaten"},
    ]


async def test_kitchen_store_shopping_crud_and_local_client_todo(hass: HomeAssistant) -> None:
    store = KitchenStore(hass, "shop_crud")
    client = LocalMcClient(store)

    item = await store.upsert_shopping_item(name="Milch", amount="1", unit="l", category="dairy", recipe_id="r1")
    assert item["name"] == "Milch"
    assert len(await store.list_shopping()) == 1

    mc_shop = await client.get_shopping_list()
    assert len(mc_shop["shoppingListCustomItems"]) == 1
    assert mc_shop["shoppingListCustomItems"][0]["isTicked"] is False

    await client.tick_custom_item(item["id"], True)
    assert (await store.list_shopping())[0]["checked"] is True

    await client.delete_custom_item(item["id"])
    assert await store.list_shopping() == []
    assert len(await store.list_shopping(include_deleted=True)) == 1

    with pytest.raises(ValueError):
        await store.upsert_shopping_item(name="   ")
    with pytest.raises(McApiError):
        await client.tick_custom_item("missing", True)
    with pytest.raises(McApiError):
        await client.delete_custom_item("missing")


async def test_firebase_sync_conflict_tombstones_echo_and_errors(hass: HomeAssistant) -> None:
    store = KitchenStore(hass, "fb_conflicts")
    client = LocalMcClient(store)

    # Seed local data + delete one recipe/list/planner to generate tombstones
    r1 = await client.create_recipe({"title": "Local Curry", "detailsImage": "/api/monsieur_cuisine_cloud/cover/abc"})
    r2 = await client.create_recipe({"title": "To Delete"})
    l1 = await client.create_custom_list("Temp List")
    p1 = await client.plan_recipe(r2["id"], date(2026, 12, 18))
    p2 = await client.plan_recipe(r1["id"], date(2026, 12, 19))
    await client.change_planned([{"id": p2["id"], "status": False}])
    await client.delete_custom_list(l1["created_list"]["id"])
    await client.trash_recipe(r2["id"])
    with pytest.raises(McApiError):
        await client.get_own_recipe(r2["id"])
    await store.upsert_shopping_item("s1", name="Butter", amount="250", unit="g")

    now_ms = 2_000_000_000_000
    # Echo back r1, s1 + pull remote updates + remote deletions
    session = _FakeSession([
        _FakeResp(
            200,
            {
                "serverTimeMs": now_ms,
                "syncMode": "local_primary",
                "accepted": {"recipes": 2, "lists": 1, "planner": 2, "shopping": 1, "notes": 0, "history": 0},
                "pull": {
                    "recipes": [
                        # Echo of r1 we just pushed — local detailsImage must stay intact!
                        {"id": str(r1["id"]), "title": "Local Curry", "updatedAtMs": now_ms, "remoteRefs": {"haRecipeId": r1["id"]}},
                        # New remote recipe
                        {"id": "fb-new", "title": "App Pasta", "updatedAtMs": now_ms},
                    ],
                    "lists": [
                        {"id": "default", "name": "Favoriten", "isDefault": True, "recipeIds": ["fb-new"], "updatedAtMs": now_ms},
                        {"id": "fb-del-list", "name": "Gone", "isDefault": False, "deleted": True, "updatedAtMs": now_ms},
                    ],
                    "planner": [
                        {"id": "fb-p1", "day": "2026-12-20", "recipeId": "fb-new", "recipeTitle": "App Pasta", "servings": 2, "updatedAtMs": now_ms},
                        {"id": "bad-day", "day": "invalid", "recipeId": "fb-new", "updatedAtMs": now_ms},
                    ],
                    "shopping": [
                        {"id": "s1", "name": "Butter", "amount": "250", "unit": "g", "checked": False, "updatedAtMs": now_ms},
                        {"id": "s2", "name": "Eier", "amount": "6", "unit": "Stück", "checked": False, "category": "dairy", "recipeId": "fb-new", "updatedAtMs": now_ms},
                    ],
                    "notes": [
                        {"recipeId": "fb-new", "note": "Lecker", "rating": 5, "cookCount": 1, "updatedAtMs": now_ms},
                    ],
                    "history": [
                        {"id": "h-remote", "recipeId": "fb-new", "title": "App Pasta", "cookedAtMs": now_ms, "source": "app"},
                    ],
                },
            },
        ),
        # Second sync: cloud_primary deletes fb-new, fb-p1, updates s2, skips stale updates
        _FakeResp(
            200,
            {
                "serverTimeMs": now_ms + 5000,
                "syncMode": "cloud_primary",
                "accepted": {},
                "pull": {
                    "recipes": [
                        {"id": "fb-new", "title": "Deleted", "deleted": True, "updatedAtMs": now_ms + 5000},
                        {"id": str(r1["id"]), "title": "Older Cloud", "updatedAtMs": 1},
                    ],
                    "planner": [
                        {"id": "fb-p1", "day": "2026-12-20", "recipeId": "fb-new", "deleted": True, "updatedAtMs": now_ms + 5000},
                    ],
                    "shopping": [
                        {"id": "s2", "name": "Eier", "amount": "10", "unit": "Stück", "checked": True, "updatedAtMs": now_ms + 5000},
                    ],
                    "history": [
                        # Duplicate history id should not be appended twice
                        {"id": "h-remote", "recipeId": "fb-new", "title": "App Pasta", "cookedAtMs": now_ms, "source": "app"},
                    ],
                },
            },
        ),
    ])

    adapter = FirebaseSyncAdapter(session, "https://demo.cloudfunctions.net/haSyncDelta", "hh1.conn1.sec1")
    assert adapter.endpoint_url == "https://demo.cloudfunctions.net/haSyncDelta"
    res1 = await adapter.sync(store)
    assert res1["sync_mode"] == "local_primary"
    # Echo preserved local cover image!
    assert (await client.get_own_recipe(r1["id"]))["detailsImage"] == "/api/monsieur_cuisine_cloud/cover/abc"
    # Tombstones cleared after push
    data = await store._ensure()
    assert data["tombstones"]["recipes"] == {}
    assert data["tombstones"]["lists"] == {}
    assert data["tombstones"]["planner"] == {}
    assert data["firebase_sync"]["last_sync_ms"] == now_ms

    # Pull-only SyncAdapter protocol call
    res2 = await adapter.pull(store, overwrite_local=True)
    assert res2["synced_recipes"] == 1
    assert res2["synced_shopping"] == 1
    assert (await client.get_own_recipe(r1["id"]))["title"] == "Local Curry"
    s2 = next(i for i in await store.list_shopping() if i["id"] == "s2")
    assert s2["checked"] is True and s2["amount"] == "10"
    assert len(await store.history(limit=20)) == 1

    # Error handling branches: 500, invalid JSON, network error, bad response shape
    err_session = _FakeSession([
        _FakeResp(500, {"error": "boom"}),
        _FakeResp(200, None, invalid_json=True),
        aiohttp.ClientError("offline"),
        _FakeResp(200, ["not-a-dict"]),
    ])
    err_adapter = FirebaseSyncAdapter(err_session, "https://demo.cloudfunctions.net/haSyncDelta", "hh1.conn1.sec1")
    for _ in range(4):
        with pytest.raises(FirebaseSyncError):
            await err_adapter.sync(store)

    for status in (401, 403):
        auth_adapter = FirebaseSyncAdapter(
            _FakeSession([_FakeResp(status, {"error": "unauthorized"})]),
            "https://demo.cloudfunctions.net/haSyncDelta",
            "hh1.conn1.sec1",
        )
        with pytest.raises(FirebaseAuthError):
            await auth_adapter.sync(store)


async def test_collect_push_covers_all_collections_and_filters_invalid_rows(
    hass: HomeAssistant,
) -> None:
    store = KitchenStore(hass, "fb_all_push")
    data = await store._ensure()
    data["recipes"].update(
        {
            "1": {"id": 1, "title": "Soup", "firebaseId": "fb-soup", "updatedAtMs": 101},
            "2": {"id": 2, "title": "Old", "updatedAtMs": 1},
            "broken": "not-a-recipe",
            "missing-id": {"title": "No id"},
        }
    )
    data["firebase_sync"]["id_map"]["recipes"]["fb-mapped"] = 3
    data["lists"].update(
        {
            "0": {"id": 0, "name": "default", "items": [1], "updatedAtMs": 101},
            "2": {"id": 2, "name": "  ", "items": [1], "updatedAtMs": 101},
            "broken": "not-a-list",
            "missing-id": {"name": "No id"},
        }
    )
    data["firebase_sync"]["id_map"]["lists"]["fb-list"] = 2
    data["planner"] = [
        {
            "id": 4,
            "plannedTime": "2026-12-20 00:00:00",
            "recipeId": 1,
            "updatedAtMs": 101,
            "mealType": "dinner",
            "servings": 2,
        },
        {"id": 5, "plannedTime": "invalid", "recipeId": 2},
        None,
        {"plannedTime": "2026-12-20"},
    ]
    data["shopping"].update(
        {
            "s1": {
                "id": "s1",
                "name": " Flour ",
                "amount": "1",
                "unit": "kg",
                "source": "unexpected",
                "category": "dry",
                "recipeId": "fb-soup",
                "updatedAtMs": 101,
            },
            "blank": {"id": "blank", "name": " "},
            "broken": "not-an-item",
        }
    )
    data["notes"].update(
        {
            "1": {
                "note": "Good",
                "rating": 6,
                "cook_count": 2,
                "last_cooked": "2026-12-10T00:00:00Z",
                "updatedAtMs": 101,
            },
            "remote-note": {"note": "Remote", "updatedAtMs": 101},
            "broken": "not-a-note",
        }
    )
    data["history"] = [
        {"recipe_id": 1, "title": "Soup", "cooked_at": "2026-12-10T00:00:00Z"},
        {"recipe_id": "fb-soup", "title": "Soup", "cooked_at": "2026-12-11T00:00:00Z", "id": "history-1"},
        {"recipe_id": 1, "title": "Invalid", "cooked_at": "not-a-date"},
        None,
    ]
    data["tombstones"]["recipes"]["deleted-recipe"] = 101
    data["tombstones"]["lists"].update({"deleted-list": 101, "default": 101})
    data["tombstones"]["planner"]["deleted-plan"] = 101

    adapter = FirebaseSyncAdapter(
        _FakeSession([]),
        "https://demo.cloudfunctions.net/haSyncDelta",
        "hh.conn.secret",
        language="en-US",
    )
    payloads, pushed = adapter._collect_push(data, since_ms=5000, now_ms=999)

    assert [row["id"] for row in payloads["recipes"]] == ["fb-soup", "deleted-recipe"]
    assert [row["name"] for row in payloads["lists"]] == ["Favourites", "Favoriten", "Deleted"]
    assert payloads["planner"][0]["mealType"] == "dinner"
    assert payloads["planner"][0]["servings"] == 2
    assert payloads["planner"][1]["deleted"] is True
    assert payloads["shopping"][0]["source"] == "ha"
    assert payloads["shopping"][0]["category"] == "dry"
    assert payloads["notes"][0]["rating"] == 5
    assert payloads["notes"][0]["lastCookedMs"] > 0
    assert len(payloads["history"]) == 2
    assert payloads["history"][1]["id"] == "history-1"
    assert pushed["recipes"] == {"fb-soup", "deleted-recipe"}
    assert pushed["lists"] == {"default", "fb-list", "deleted-list"}


async def test_sync_chunks_large_recipe_pushes(hass: HomeAssistant) -> None:
    store = KitchenStore(hass, "fb_chunks")
    data = await store._ensure()
    data["recipes"].update(
        {
            str(recipe_id): {
                "id": recipe_id,
                "title": f"Recipe {recipe_id}",
                "updatedAtMs": 1,
            }
            for recipe_id in range(1, 102)
        }
    )
    session = _FakeSession(
        [
            _FakeResp(
                200,
                {
                    "serverTimeMs": 2_000_000_000_000,
                    "syncMode": "local_primary",
                    "accepted": {"recipes": 100},
                    "pull": {},
                },
            ),
            _FakeResp(
                200,
                {
                    "serverTimeMs": 2_000_000_000_001,
                    "syncMode": "cloud_primary",
                    "accepted": {"recipes": 1},
                    "pull": {},
                },
            ),
        ]
    )
    adapter = FirebaseSyncAdapter(session, "https://demo.cloudfunctions.net/haSyncDelta", "hh.conn.secret")

    result = await adapter.sync(store)

    assert len(session.calls) == 2
    assert len(session.calls[0]["json"]["push"]["recipes"]) == 100
    assert len(session.calls[1]["json"]["push"]["recipes"]) == 1
    assert result["accepted"]["recipes"] == 101
    assert result["sync_mode"] == "cloud_primary"

    wrapper_session = _FakeSession(
        [
            _FakeResp(
                200,
                {
                    "serverTimeMs": 2_000_000_000_002,
                    "syncMode": "local_primary",
                    "accepted": {},
                    "pull": {},
                },
            )
        ]
    )
    wrapped = await sync_with_firebase(
        store,
        wrapper_session,  # type: ignore[arg-type]
        "https://demo.cloudfunctions.net/haSyncDelta",
        "hh.conn.secret",
    )
    assert wrapped["server_time_ms"] == 2_000_000_000_002


async def test_firebase_adapter_id_resolution_branches(hass: HomeAssistant) -> None:
    store = KitchenStore(hass, "fb_id_resolution")
    data = await store._ensure()
    data["recipes"].update({"10": {"id": 10}, "89": {"id": 89, "firebaseId": "other-recipe"}})
    data["lists"].update({"10": {"id": 10, "firebaseId": "fb-list-10"}, "89": {"id": 89, "firebaseId": "other-list"}})
    data["planner"] = [{"id": 10}, {"id": 89, "firebaseId": "other-plan"}]
    data["firebase_sync"]["id_map"]["recipes"].update({"mapped-recipe": 11, "mapped-10": 10})
    data["firebase_sync"]["id_map"]["lists"]["mapped-list"] = 11
    data["firebase_sync"]["id_map"]["planner"]["mapped-plan"] = 11
    adapter = FirebaseSyncAdapter(_FakeSession([]), "https://demo.cloudfunctions.net/haSyncDelta", "hh.conn.secret")

    assert adapter._recipe_fb_id(data, 10) == "mapped-10"
    assert adapter._recipe_fb_id(data, 11) == "mapped-recipe"
    assert adapter._recipe_fb_id(data, 99) == "99"
    assert adapter._list_fb_id(data, 0) == "default"
    assert adapter._list_fb_id(data, 10) == "fb-list-10"
    assert adapter._list_fb_id(data, 11) == "mapped-list"
    assert adapter._list_fb_id(data, 99) == "99"
    assert adapter._planner_fb_id(data, {"id": 10, "firebaseId": "explicit-plan"}) == "explicit-plan"
    assert adapter._planner_fb_id(data, {"id": 11}) == "mapped-plan"
    assert adapter._planner_fb_id(data, {"id": 99}) == "99"

    assert adapter._resolve_local_recipe_id(store, data, "mapped-recipe") == 11
    assert adapter._resolve_local_recipe_id(store, data, "linked-recipe", remote_refs={"haRecipeId": 12}) == 12
    assert adapter._resolve_local_recipe_id(store, data, "88") == 88
    assert adapter._resolve_local_recipe_id(store, data, "89", create_if_missing=False) is None
    assert adapter._resolve_local_recipe_id(store, data, "new-recipe") is not None
    assert adapter._resolve_local_list_id(store, data, "default", is_default=True) == 0
    assert adapter._resolve_local_list_id(store, data, "mapped-list") == 11
    assert adapter._resolve_local_list_id(store, data, "88") == 88
    assert adapter._resolve_local_list_id(store, data, "89", create_if_missing=False) is None
    assert adapter._resolve_local_list_id(store, data, "new-list") is not None
    assert adapter._resolve_local_planner_id(store, data, "mapped-plan") == 11
    assert adapter._resolve_local_planner_id(store, data, "88") == 88
    assert adapter._resolve_local_planner_id(store, data, "89", create_if_missing=False) is None
    assert adapter._resolve_local_planner_id(store, data, "new-plan") is not None


async def test_apply_pull_merges_conflicts_and_all_collection_types(hass: HomeAssistant) -> None:
    store = KitchenStore(hass, "fb_apply_pull")
    data = await store._ensure()
    data["recipes"].update(
        {
            "1": {"id": 1, "title": "Local", "updatedAtMs": 10, "firebaseId": "fb-r1"},
            "2": {"id": 2, "title": "Delete me", "updatedAtMs": 10},
        }
    )
    data["firebase_sync"]["id_map"]["recipes"].update({"fb-r1": 1})
    data["lists"].update(
        {
            "0": {"id": 0, "name": "default", "items": [1, 2], "updatedAtMs": 10},
            "3": {"id": 3, "name": "Delete me", "items": [], "updatedAtMs": 10},
            "4": {"id": 4, "name": "Keep local", "items": [], "updatedAtMs": 50},
        }
    )
    data["firebase_sync"]["id_map"]["lists"].update({"fb-list-del": 3, "fb-list-stale": 4})
    data["planner"] = [
        {"id": 5, "recipeId": 1, "updatedAtMs": 10},
        {"id": 6, "recipeId": 1, "updatedAtMs": 50},
        {"id": 7, "recipeId": 1, "updatedAtMs": 10},
    ]
    data["firebase_sync"]["id_map"]["planner"].update(
        {"fb-plan-del": 5, "fb-plan-stale": 6, "fb-plan-echo": 7}
    )
    data["shopping"].update(
        {
            "s-stale": {"id": "s-stale", "name": "Keep local", "updatedAtMs": 50},
            "s-echo": {"id": "s-echo", "name": "Echo", "updatedAtMs": 10},
        }
    )
    data["notes"]["1"] = {
        "note": "Old note",
        "cook_count": 3,
        "last_cooked": "2026-12-01T00:00:00Z",
        "updatedAtMs": 10,
    }
    data["notes"]["2"] = {"note": "Keep local", "updatedAtMs": 50}
    data["history"] = [
        {"id": "h-existing", "recipe_id": 1, "title": "Already cooked", "cooked_at": "2026-12-01T00:00:00Z"}
    ]

    adapter = FirebaseSyncAdapter(_FakeSession([]), "https://demo.cloudfunctions.net/haSyncDelta", "hh.conn.secret")
    pushed = {
        "recipes": set(),
        "lists": set(),
        "planner": {"fb-plan-echo"},
        "shopping": {"s-echo"},
        "notes": set(),
        "history": set(),
    }
    pulled = {
        "recipes": [
            {"id": "fb-r1", "title": "Updated soup", "updatedAtMs": 20},
            {"id": "fb-r1", "title": "Stale soup", "updatedAtMs": 10},
            {"id": "fb-r2", "deleted": True, "remoteRefs": {"haRecipeId": 2}, "updatedAtMs": 20},
            {"title": "Missing id"},
        ],
        "lists": [
            {"id": "default", "isDefault": True, "recipeIds": ["fb-r1", "unknown", "fb-r1"], "updatedAtMs": 20},
            {"id": "fb-list-del", "deleted": True, "updatedAtMs": 20},
            {"id": "fb-list-stale", "name": "Cloud old", "updatedAtMs": 20},
            {"id": "fb-list-new", "name": "From app", "recipeIds": ["fb-r1", "unknown"], "updatedAtMs": 20},
            {"id": "fb-list-invalid"},
        ],
        "planner": [
            {"id": "fb-plan-del", "deleted": True, "updatedAtMs": 20},
            {"id": "fb-plan-stale", "day": "2026-12-20", "recipeId": "fb-r1", "updatedAtMs": 20},
            {"id": "fb-plan-echo", "day": "2026-12-22", "recipeId": "fb-r1", "updatedAtMs": 20},
            {
                "id": "fb-plan-new",
                "day": "2026-12-21",
                "recipeId": "fb-r1",
                "recipeTitle": "Soup",
                "mealType": "dinner",
                "servings": 2,
                "updatedAtMs": 20,
            },
            {"id": "fb-plan-invalid", "day": "bad", "recipeId": "fb-r1"},
        ],
        "shopping": [
            {"id": "s-echo", "updatedAtMs": 20},
            {"id": "s-stale", "name": "Cloud old", "updatedAtMs": 20},
            {"id": "s-new", "name": "Milk", "source": "invalid", "category": "dairy", "recipeId": "fb-r1", "updatedAtMs": 20},
            {"id": "s-deleted", "deleted": True, "updatedAtMs": 20},
        ],
        "notes": [
            {"recipeId": "fb-r1", "note": "New note", "rating": 0, "cookCount": 2, "updatedAtMs": 20},
            {"recipeId": "unmapped-recipe", "note": "Remote note", "rating": 5, "lastCookedMs": 1_765_000_000_000, "updatedAtMs": 20},
            {"recipeId": "2", "note": "Stale note", "updatedAtMs": 10},
        ],
        "history": [
            {"id": "h-existing", "recipeId": "fb-r1", "title": "Duplicate", "cookedAtMs": 1_765_000_000_000},
            {"id": "h-new", "recipeId": "fb-r1", "title": "New cook", "cookedAtMs": 1_765_000_000_001},
            {"title": "Missing id"},
        ],
    }

    counts = adapter._apply_pull(
        store,
        data,
        pulled,
        cloud_wins=True,
        pushed_ids=pushed,
        server_time_ms=30,
    )

    assert data["recipes"]["1"]["title"] == "Updated soup"
    assert "2" not in data["recipes"]
    assert data["lists"]["0"]["items"] == [1]
    assert "3" not in data["lists"]
    assert data["lists"]["4"]["name"] == "Keep local"
    assert any(row.get("firebaseId") == "fb-list-new" and len(row["items"]) == 1 for row in data["lists"].values())
    assert all(row["id"] != 5 for row in data["planner"])
    assert any(row["id"] == 6 for row in data["planner"])
    assert next(row for row in data["planner"] if row["id"] == 7)["updatedAtMs"] == 20_000
    assert data["shopping"]["s-echo"]["updatedAtMs"] == 20_000
    assert data["shopping"]["s-new"]["source"] == "app"
    assert data["shopping"]["s-deleted"]["name"] == "Deleted"
    assert data["notes"]["1"]["rating"] is None
    assert data["notes"]["1"]["cook_count"] == 3
    assert data["notes"]["unmapped-recipe"]["rating"] == 5
    assert len(data["history"]) == 2
    assert counts["history"] == 1


async def test_options_coordinator_service_and_diagnostics_redaction(hass: HomeAssistant) -> None:
    assert await async_setup_component(hass, "http", {})
    fb_url = "https://europe-west3-ihatecooking.cloudfunctions.net/haSyncDelta"
    fb_token = "hh_secret_1.conn_2.raw_secret_token_xyz"

    entry = MockConfigEntry(
        domain=DOMAIN,
        version=2,
        unique_id="local_fb_test",
        title="Monsieur Cooking",
        data={CONF_MODE: MODE_LOCAL, CONF_REGION: "LOCAL"},
        options={
            CONF_SYNC_MODE: SYNC_MODE_LOCAL_PRIMARY,
            CONF_FIREBASE_URL: fb_url,
            CONF_FIREBASE_TOKEN: fb_token,
        },
    )
    entry.add_to_hass(hass)

    fake_sync_result = {
        "server_time_ms": 1_765_900_000_000,
        "sync_mode": "local_primary",
        "accepted": {"recipes": 0, "lists": 0, "planner": 0, "shopping": 0, "notes": 0, "history": 0},
        "pulled": {"recipes": 0, "lists": 0, "planner": 1, "shopping": 1, "notes": 0, "history": 0},
        "synced_recipes": 0,
    }

    with patch(
        "custom_components.monsieur_cuisine_cloud.firebase_sync.sync_with_firebase",
        new=AsyncMock(return_value=fake_sync_result),
    ) as mock_sync:
        assert await hass.config_entries.async_setup(entry.entry_id)
        await hass.async_block_till_done()
        assert mock_sync.await_count >= 1

    # Diagnostics MUST redact the Firebase Bearer token!
    diag = await async_get_config_entry_diagnostics(hass, entry)
    assert fb_token not in str(diag)
    assert diag["entry"]["options"][CONF_FIREBASE_TOKEN] == "**REDACTED**"
    assert diag["entry"]["options"][CONF_FIREBASE_URL] == fb_url

    relay = await hass.config_entries.options.async_init(entry.entry_id)
    relay = await hass.config_entries.options.async_configure(relay["flow_id"], {"next_step_id": "relay"})
    assert relay["step_id"] == "relay"
    invalid = await hass.config_entries.options.async_configure(relay["flow_id"], {CONF_RELAY_ENABLED: True})
    assert invalid["type"] is FlowResultType.FORM
    assert invalid["errors"] == {
        CONF_RELAY_AGENT: "relay_agent_invalid",
        CONF_RELAY_USER: "relay_user_invalid",
    }
    disabled = await hass.config_entries.options.async_configure(relay["flow_id"], {CONF_RELAY_ENABLED: False})
    assert disabled["type"] is FlowResultType.CREATE_ENTRY
    assert entry.options[CONF_RELAY_ENABLED] is False

    # Options flow validation errors & saving. Connected, the flow shows only status and disconnect,
    # so disconnect first; the manual fields come back only when not connected.
    opt = await hass.config_entries.options.async_init(entry.entry_id)
    opt = await hass.config_entries.options.async_configure(opt["flow_id"], {"next_step_id": "sync"})
    assert opt["step_id"] == "sync_connected"
    await hass.config_entries.options.async_configure(opt["flow_id"], {"disconnect_firebase": True})
    opt = await hass.config_entries.options.async_init(entry.entry_id)
    opt = await hass.config_entries.options.async_configure(opt["flow_id"], {"next_step_id": "sync"})
    assert opt["step_id"] == "sync"
    # Invalid URL & token
    bad = await hass.config_entries.options.async_configure(
        opt["flow_id"],
        {"advanced": {CONF_FIREBASE_URL: "http://bad.local", CONF_FIREBASE_TOKEN: "bad"}},
    )
    assert bad["type"] is FlowResultType.FORM
    assert bad["errors"][CONF_FIREBASE_URL] == "firebase_url_invalid"
    assert bad["errors"][CONF_FIREBASE_TOKEN] == "firebase_token_invalid"

    # Incomplete pair (token without URL)
    inc = await hass.config_entries.options.async_configure(
        opt["flow_id"],
        {"advanced": {CONF_FIREBASE_URL: "", CONF_FIREBASE_TOKEN: fb_token}},
    )
    assert inc["type"] is FlowResultType.FORM
    assert inc["errors"]["base"] == "firebase_pair_incomplete"

    # Valid save + sync_firebase_now (handles FirebaseSyncError gracefully)
    with patch(
        "custom_components.monsieur_cuisine_cloud.firebase_sync.sync_with_firebase",
        new=AsyncMock(side_effect=FirebaseSyncError("transient")),
    ):
        ok = await hass.config_entries.options.async_configure(
            opt["flow_id"],
            {
                "advanced": {
                    CONF_FIREBASE_URL: fb_url,
                    CONF_FIREBASE_TOKEN: fb_token,
                    "sync_firebase_now": True,
                },
            },
        )
    assert ok["type"] is FlowResultType.CREATE_ENTRY
    # Existing token preserved when password box left blank
    assert entry.options[CONF_FIREBASE_TOKEN] == fb_token

    # Service sync_firebase: happy path, auth error, sync error, non-admin denied
    with patch(
        "custom_components.monsieur_cuisine_cloud.firebase_sync.sync_with_firebase",
        new=AsyncMock(return_value=fake_sync_result),
    ):
        resp = await hass.services.async_call(
            DOMAIN, SERVICE_SYNC_FIREBASE, {"config_entry_id": entry.entry_id},
            blocking=True, return_response=True,
        )
        assert resp["server_time_ms"] == fake_sync_result["server_time_ms"]

    with patch(
        "custom_components.monsieur_cuisine_cloud.firebase_sync.sync_with_firebase",
        new=AsyncMock(side_effect=FirebaseAuthError("401")),
    ):
        with pytest.raises(HomeAssistantError):
            await hass.services.async_call(
                DOMAIN, SERVICE_SYNC_FIREBASE, {"config_entry_id": entry.entry_id}, blocking=True,
            )

    with patch(
        "custom_components.monsieur_cuisine_cloud.firebase_sync.sync_with_firebase",
        new=AsyncMock(side_effect=FirebaseSyncError("500")),
    ):
        with pytest.raises(HomeAssistantError):
            await hass.services.async_call(
                DOMAIN, SERVICE_SYNC_FIREBASE, {"config_entry_id": entry.entry_id}, blocking=True,
            )

    non_admin = SimpleNamespace(id="u-nonadmin", is_active=True, is_admin=False, permissions=PolicyPermissions({}, None))
    with patch.object(hass.auth, "async_get_user", new=AsyncMock(return_value=non_admin)):
        with pytest.raises(Unauthorized):
            await hass.services.async_call(
                DOMAIN, SERVICE_SYNC_FIREBASE, {"config_entry_id": entry.entry_id},
                blocking=True, context=Context(user_id="u-nonadmin"),
            )

    # Coordinator resilience on FirebaseAuthError & FirebaseSyncError
    for exc in (FirebaseAuthError("bad token"), FirebaseSyncError("timeout")):
        with patch(
            "custom_components.monsieur_cuisine_cloud.firebase_sync.sync_with_firebase",
            new=AsyncMock(side_effect=exc),
        ):
            await entry.runtime_data["account"].async_refresh()
            assert entry.runtime_data["account"].last_update_success is True

    # Disconnect Firebase by clearing URL
    opt2 = await hass.config_entries.options.async_init(entry.entry_id)
    opt2 = await hass.config_entries.options.async_configure(opt2["flow_id"], {"next_step_id": "sync"})
    cleared = await hass.config_entries.options.async_configure(
        opt2["flow_id"], {"disconnect_firebase": True},
    )
    assert cleared["type"] is FlowResultType.CREATE_ENTRY
    assert CONF_FIREBASE_URL not in entry.options
    assert CONF_FIREBASE_TOKEN not in entry.options

    with pytest.raises(HomeAssistantError):
        await hass.services.async_call(
            DOMAIN, SERVICE_SYNC_FIREBASE, {"config_entry_id": entry.entry_id}, blocking=True,
        )

    assert await hass.config_entries.async_unload(entry.entry_id)


async def test_a_failed_sync_keeps_local_data_and_the_last_sync_time(hass: HomeAssistant) -> None:
    store = KitchenStore(hass, "fb_failed_sync")
    client = LocalMcClient(store)
    recipe = await client.create_recipe({"title": "Stays"})
    await store.upsert_shopping_item("s1", name="Butter", amount="250", unit="g")
    before = await store.list_shopping()
    data = await store._ensure()
    data["firebase_sync"]["last_sync_ms"] = 1_700_000_000_000

    failing = FirebaseSyncAdapter(
        _FakeSession([_FakeResp(500, {"error": "boom"}), aiohttp.ClientError("offline")]),
        "https://demo.cloudfunctions.net/haSyncDelta",
        "hh1.conn1.sec1",
    )
    for _ in range(2):
        with pytest.raises(FirebaseSyncError):
            await failing.sync(store)

    assert (await client.get_own_recipe(recipe["id"]))["title"] == "Stays"
    assert await store.list_shopping() == before
    assert (await store._ensure())["firebase_sync"]["last_sync_ms"] == 1_700_000_000_000


def test_the_data_sync_request_times_out_after_thirty_seconds() -> None:
    from custom_components.monsieur_cuisine_cloud import firebase_sync

    assert firebase_sync._DEFAULT_TIMEOUT.total == 30
