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
    assert validate_sync_url("https://europe-west3-demo.cloudfunctions.net/haSyncDelta")
    assert validate_sync_url("http://localhost:5001/haSyncDelta")
    assert not validate_sync_url("http://example.com/haSyncDelta")
    assert not validate_sync_url("")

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
                ],
                "steps": [
                    {"title": "", "description": ""},
                    {"title": "Mix", "description": "Mix well", "mode": {"type": "customized", "deviceSettings": [{"time": 60, "temperature": 90, "speed": 3, "clockwise": True}]}},
                ],
            }
        ],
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
        language="en-US",
    )
    assert ha_back["firebaseSource"] == "photo_scan"
    assert ha_back["firebaseVisibility"] == "friends"
    assert ha_back["firebaseCategory"] == "Soups"
    assert ha_back["firebaseCoverPath"] == "households/h1/covers/77.jpg"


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
    await client.delete_recipe(r2["id"])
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

    adapter = FirebaseSyncAdapter(session, "https://example.com/haSyncDelta", "hh1.conn1.sec1")
    assert adapter.endpoint_url == "https://example.com/haSyncDelta"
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
    err_adapter = FirebaseSyncAdapter(err_session, "https://example.com/haSyncDelta", "hh1.conn1.sec1")
    for _ in range(4):
        with pytest.raises(FirebaseSyncError):
            await err_adapter.sync(store)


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

    # Options flow validation errors & saving
    opt = await hass.config_entries.options.async_init(entry.entry_id)
    opt = await hass.config_entries.options.async_configure(opt["flow_id"], {"next_step_id": "sync"})
    # Invalid URL & token
    bad = await hass.config_entries.options.async_configure(
        opt["flow_id"],
        {CONF_SYNC_MODE: SYNC_MODE_LOCAL_PRIMARY, CONF_FIREBASE_URL: "http://bad.local", CONF_FIREBASE_TOKEN: "bad"},
    )
    assert bad["type"] is FlowResultType.FORM
    assert bad["errors"][CONF_FIREBASE_URL] == "firebase_url_invalid"
    assert bad["errors"][CONF_FIREBASE_TOKEN] == "firebase_token_invalid"

    # Incomplete pair (token without URL)
    inc = await hass.config_entries.options.async_configure(
        opt["flow_id"],
        {CONF_SYNC_MODE: SYNC_MODE_LOCAL_PRIMARY, CONF_FIREBASE_URL: "", CONF_FIREBASE_TOKEN: fb_token},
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
                CONF_SYNC_MODE: SYNC_MODE_LOCAL_PRIMARY,
                CONF_FIREBASE_URL: fb_url,
                "sync_firebase_now": True,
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

    non_admin = SimpleNamespace(id="u-nonadmin", is_admin=False, permissions=PolicyPermissions({}, None))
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
        opt2["flow_id"], {CONF_SYNC_MODE: SYNC_MODE_LOCAL_ONLY, CONF_FIREBASE_URL: ""},
    )
    assert cleared["type"] is FlowResultType.CREATE_ENTRY
    assert CONF_FIREBASE_URL not in entry.options
    assert CONF_FIREBASE_TOKEN not in entry.options

    with pytest.raises(HomeAssistantError):
        await hass.services.async_call(
            DOMAIN, SERVICE_SYNC_FIREBASE, {"config_entry_id": entry.entry_id}, blocking=True,
        )

    assert await hass.config_entries.async_unload(entry.entry_id)
