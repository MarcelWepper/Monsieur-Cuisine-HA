"""Unit tests (without Home Assistant Core) for FirebaseSyncAdapter contract & mappers."""
from __future__ import annotations

import asyncio
import importlib.util
import sys
import types
from pathlib import Path
from typing import Any

import pytest

COMPONENT = Path(__file__).resolve().parents[1] / "custom_components" / "monsieur_cuisine_cloud"


def _load_modules() -> tuple[Any, Any]:
    """Load kitchen_store and firebase_sync with lightweight HA storage stubs."""
    # Provide minimal homeassistant stubs only if HA is not installed in this venv.
    if "homeassistant.helpers.storage" not in sys.modules:
        ha = sys.modules.setdefault("homeassistant", types.ModuleType("homeassistant"))
        ha_core = sys.modules.setdefault("homeassistant.core", types.ModuleType("homeassistant.core"))
        ha_helpers = sys.modules.setdefault("homeassistant.helpers", types.ModuleType("homeassistant.helpers"))
        ha_storage = sys.modules.setdefault("homeassistant.helpers.storage", types.ModuleType("homeassistant.helpers.storage"))

        class _HomeAssistant:
            pass

        class _Store:
            def __init__(self, hass: Any, version: int, key: str, **kwargs: Any) -> None:
                self._data: Any = None

            async def async_load(self) -> Any:
                return self._data

            async def async_save(self, data: Any) -> None:
                self._data = data

        ha_core.HomeAssistant = _HomeAssistant  # type: ignore[attr-defined]
        ha_storage.Store = _Store  # type: ignore[attr-defined]

    pkg_name = "mc_unit_pkg"
    if pkg_name not in sys.modules:
        pkg = types.ModuleType(pkg_name)
        pkg.__path__ = [str(COMPONENT)]  # type: ignore[attr-defined]
        sys.modules[pkg_name] = pkg

    def _import_sub(name: str) -> Any:
        full = f"{pkg_name}.{name}"
        if full in sys.modules:
            return sys.modules[full]
        file_path = COMPONENT / Path(*name.split(".")).with_suffix(".py")
        if not file_path.is_file():
            file_path = COMPONENT / Path(*name.split(".")) / "__init__.py"
        spec = importlib.util.spec_from_file_location(
            full,
            file_path,
            submodule_search_locations=[str(file_path.parent)] if file_path.name == "__init__.py" else None,
        )
        assert spec and spec.loader
        mod = importlib.util.module_from_spec(spec)
        sys.modules[full] = mod
        spec.loader.exec_module(mod)
        return mod

    _import_sub("const")
    _import_sub("mcbridge")
    _import_sub("mcbridge.models")
    _import_sub("mcbridge.payload")
    _import_sub("mcbridge.account")
    _import_sub("mcbridge.client")
    ks = _import_sub("kitchen_store")
    fs = _import_sub("firebase_sync")
    return ks, fs


def _load_with_real_aiohttp() -> tuple[Any, Any]:
    """Another stubbed test replaces aiohttp globally; load against the real one, then restore."""
    def _names() -> list[str]:
        return [m for m in sys.modules if m == "aiohttp" or m.startswith("aiohttp.")]

    previous = {}
    if "aiohttp" in sys.modules and not hasattr(sys.modules["aiohttp"], "ClientTimeout"):
        previous = {name: sys.modules.pop(name) for name in _names()}
    try:
        return _load_modules()
    finally:
        if previous:
            for name in _names():
                del sys.modules[name]
            sys.modules.update(previous)


KS, FS = _load_with_real_aiohttp()


class _FakeResponse:
    def __init__(self, status: int, body: Any, *, bad_json: bool = False) -> None:
        self.status = status
        self._body = body
        self._bad_json = bad_json

    async def __aenter__(self) -> _FakeResponse:
        return self

    async def __aexit__(self, *args: Any) -> None:
        return None

    async def json(self, content_type: Any = None) -> Any:
        if self._bad_json:
            raise ValueError("not json")
        return self._body


class _FakeSession:
    def __init__(self, responses: list[_FakeResponse]) -> None:
        self._responses = list(responses)
        self.calls: list[dict[str, Any]] = []

    def post(self, url: str, *, json: Any = None, headers: Any = None, timeout: Any = None) -> _FakeResponse:
        self.calls.append({"url": url, "json": json, "headers": headers})
        return self._responses.pop(0)


def test_token_and_url_validation() -> None:
    assert FS.validate_connector_token("hh123.conn456.supersecret789") is True
    assert FS.validate_connector_token("missing.parts") is False
    assert FS.validate_connector_token("a..c") is False
    assert FS.validate_connector_token("a.b.c with space") is False
    assert FS.validate_connector_token("") is False

    assert FS.validate_sync_url("https://europe-west3-ihatecooking.cloudfunctions.net/haSyncDelta") is True
    assert FS.validate_sync_url("http://127.0.0.1:5001/proj/europe-west3/haSyncDelta") is True
    assert FS.validate_sync_url("http://localhost:5001/haSyncDelta") is True
    assert FS.validate_sync_url("http://192.168.1.50:5001/haSyncDelta") is False
    assert FS.validate_sync_url("ftp://example.com/haSyncDelta") is False
    assert FS.validate_sync_url("") is False


@pytest.mark.parametrize(
    "url",
    [
        "https://example.test/haSyncDelta",
        "https://192.168.1.50/haSyncDelta",
        "https://[::1]/haSyncDelta",
        "https://host.cloudfunctions.net.evil.example/haSyncDelta",
        "https://evilcloudfunctions.net/haSyncDelta",
        "https://cloudfunctions.net/haSyncDelta",
        "https://good.cloudfunctions.net@evil.example/haSyncDelta",
        "https://user:pw@good.cloudfunctions.net/haSyncDelta",
        "https://good.cloudfunctions.net:8443/haSyncDelta",
        "https://good.cloudfunctions.net:notaport/haSyncDelta",
        "http://good.cloudfunctions.net/haSyncDelta",
        "http://localhost.evil.example/haSyncDelta",
    ],
)
def test_a_foreign_host_never_receives_the_connector_token(url: str) -> None:
    assert FS.validate_sync_url(url) is False
    with pytest.raises(ValueError):
        FS.FirebaseSyncAdapter(None, url, "hh.conn.secret")


def test_the_project_host_and_the_emulator_are_accepted() -> None:
    assert FS.validate_sync_url(FS.DEFAULT_SYNC_URL) is True
    assert FS.validate_sync_url("https://Europe-West3-Demo.CloudFunctions.net:443/haSyncDelta") is True
    assert FS.validate_sync_url("http://127.0.0.1:5001/p/europe-west3/haSyncDelta") is True
    assert FS.validate_sync_url("http://localhost:5001/haSyncDelta") is True


def test_recipe_roundtrip_ha_to_firebase_and_back() -> None:
    ha_recipe = {
        "id": 1042,
        "title": "K&auml;se-Lauch-Suppe",
        "description": "Cremig &amp; schnell",
        "complexityId": 142,
        "lastUpdated": "2026-12-13T10:00:00Z",
        "tags": ["Suppe", "Winter", "suppe"],
        "categories": [{"id": 228, "name": "Suppen &amp; Eintöpfe"}],
        "servingSizes": [
            {
                "amount": 4,
                "unit": "Portionen",
                "preparationTime": 10,
                "readyInTime": 30,
                "ingredientGroups": [
                    {
                        "name": "Zutaten",
                        "ingredients": [
                            {"name": "Hackfleisch", "amount": "500", "unit": "g"},
                            {"name": "Lauch", "amount": "2", "unit": "Stück"},
                        ],
                    }
                ],
                "steps": [
                    {
                        "title": "Anbraten",
                        "description": "Hackfleisch kräftig anbraten",
                        "mode": {
                            "type": "roasting",
                            "deviceSettings": [{"time": 420, "temperature": 120, "speed": 1, "clockwise": False}],
                        },
                    }
                ],
            }
        ],
    }

    fb_doc = FS.ha_recipe_to_firebase(ha_recipe)
    assert fb_doc["id"] == "1042"
    assert fb_doc["title"] == "Käse-Lauch-Suppe"
    assert fb_doc["summary"] == "Cremig & schnell"
    assert fb_doc["difficulty"] == "easy"
    assert fb_doc["servings"] == 4
    assert fb_doc["prepMinutes"] == 10
    assert fb_doc["totalMinutes"] == 30
    assert len(fb_doc["ingredients"]) == 2
    assert fb_doc["steps"][0]["durationSec"] == 420
    assert fb_doc["steps"][0]["tempC"] == 120
    assert fb_doc["steps"][0]["reverse"] is True
    assert fb_doc["remoteRefs"] == {"haRecipeId": 1042}
    assert fb_doc["tags"] == ["Suppe", "Winter", "Suppen & Eintöpfe"]

    rebuilt = FS.firebase_recipe_to_ha(fb_doc, local_id=1042, existing={"detailsImage": "/api/local/cover"})
    assert rebuilt["id"] == 1042
    assert rebuilt["title"] == "Käse-Lauch-Suppe"
    assert rebuilt["detailsImage"] == "/api/local/cover"
    assert rebuilt["servingSizes"][0]["amount"] == 4
    assert rebuilt["servingSizes"][0]["steps"][0]["mode"]["deviceSettings"][0]["temperature"] == 120


def test_sync_pushes_and_pulls_all_six_collections_with_bearer_token() -> None:
    async def _run() -> None:
        store = KS.KitchenStore(None, "unit_entry")
        client = KS.LocalMcClient(store)
        rec = await client.create_recipe({"title": "Pasta Napoli", "name": "Pasta Napoli"})
        rid = rec["id"]
        await client.add_recipes_to_list([rid], list_id=0)
        lst = await client.create_custom_list("Favoriten Woche")
        lid = lst["created_list"]["id"]
        await client.add_recipes_to_list([rid], list_id=lid)
        from datetime import date
        await client.plan_recipe(rid, date(2026, 12, 14))
        await store.upsert_shopping_item(name="Tomaten", amount="500", unit="g", category="produce")
        await store.set_note(rid, note="Mehr Basilikum", rating=5)
        await store.record_cook(rid, "Pasta Napoli")

        token = "hh_abc.conn_xyz.secret_0123456789"
        server_now = 1_765_700_000_000
        session = _FakeSession([
            _FakeResponse(
                200,
                {
                    "serverTimeMs": server_now,
                    "syncMode": "local_primary",
                    "accepted": {
                        "recipes": 1, "lists": 2, "planner": 1,
                        "shopping": 1, "notes": 1, "history": 1,
                    },
                    "pull": {
                        "recipes": [
                            {
                                "id": "fb-rec-1",
                                "title": "Wiener Gulasch",
                                "servings": 4,
                                "prepMinutes": 15,
                                "totalMinutes": 60,
                                "difficulty": "medium",
                                "ingredients": [{"name": "Rindfleisch", "amount": "600", "unit": "g"}],
                                "steps": [{"text": "Schmoren", "durationSec": 1800, "tempC": 100, "speed": 1}],
                                "updatedAtMs": server_now,
                            }
                        ],
                        "lists": [
                            {
                                "id": "fb-list-1",
                                "name": "App Favoriten",
                                "isDefault": False,
                                "recipeIds": ["fb-rec-1"],
                                "deleted": False,
                                "updatedAtMs": server_now,
                            }
                        ],
                        "planner": [
                            {
                                "id": "fb-plan-1",
                                "day": "2026-12-15",
                                "recipeId": "fb-rec-1",
                                "recipeTitle": "Wiener Gulasch",
                                "mealType": "dinner",
                                "deleted": False,
                                "updatedAtMs": server_now,
                            }
                        ],
                        "shopping": [
                            {
                                "id": "fb-shop-1",
                                "name": "Paprikapulver",
                                "amount": "2",
                                "unit": "EL",
                                "checked": False,
                                "source": "app",
                                "deleted": False,
                                "updatedAtMs": server_now,
                            }
                        ],
                        "notes": [
                            {
                                "recipeId": "fb-rec-1",
                                "note": "Corgi meint: essbar.",
                                "rating": 4,
                                "cookCount": 2,
                                "lastCookedMs": server_now - 1000,
                                "updatedAtMs": server_now,
                            }
                        ],
                        "history": [
                            {
                                "id": "fb-hist-1",
                                "recipeId": "fb-rec-1",
                                "title": "Wiener Gulasch",
                                "cookedAtMs": server_now - 1000,
                                "source": "app",
                            }
                        ],
                    },
                },
            )
        ])

        adapter = FS.FirebaseSyncAdapter(
            session, "https://europe-west3-ihatecooking.cloudfunctions.net/haSyncDelta", token
        )
        res = await adapter.sync(store)

        # Verify request contract & Bearer header
        assert len(session.calls) == 1
        call = session.calls[0]
        assert call["headers"]["Authorization"] == f"Bearer {token}"
        push = call["json"]["push"]
        assert len(push["recipes"]) == 1
        assert len(push["lists"]) == 2
        assert len(push["planner"]) == 1
        assert len(push["shopping"]) == 1
        assert len(push["notes"]) == 1
        assert len(push["history"]) == 1

        # Verify pulled data landed in KitchenStore across all 6 collections
        assert res["pulled"] == {
            "recipes": 1, "lists": 1, "planner": 1,
            "shopping": 1, "notes": 1, "history": 1,
        }
        assert (await client.list_own_recipes())["total"] == 2
        shopping_names = [i["name"] for i in await store.list_shopping()]
        assert "Tomaten" in shopping_names and "Paprikapulver" in shopping_names
        assert len(await store.history(limit=10)) == 2

    asyncio.run(_run())


def test_auth_error_never_leaks_bearer_token() -> None:
    async def _run() -> None:
        store = KS.KitchenStore(None, "auth_err")
        secret = "SUPER_SECRET_RAW_VALUE_999"
        token = f"hh1.conn1.{secret}"
        session = _FakeSession([_FakeResponse(401, {"error": "unauthorized"})])
        adapter = FS.FirebaseSyncAdapter(session, "https://demo.cloudfunctions.net/haSyncDelta", token)
        with pytest.raises(FS.FirebaseAuthError) as exc_info:
            await adapter.sync(store)
        assert secret not in str(exc_info.value)

    asyncio.run(_run())


def test_chunked_push_respects_zod_batch_limits() -> None:
    async def _run() -> None:
        store = KS.KitchenStore(None, "chunk_test")
        client = KS.LocalMcClient(store)
        for i in range(105):
            await client.create_recipe({"title": f"Recipe {i}"})

        server_now = 1_765_800_000_000
        session = _FakeSession([
            _FakeResponse(200, {"serverTimeMs": server_now, "syncMode": "local_primary", "accepted": {"recipes": 100}, "pull": {}}),
            _FakeResponse(200, {"serverTimeMs": server_now + 1, "syncMode": "local_primary", "accepted": {"recipes": 5}, "pull": {}}),
        ])
        adapter = FS.FirebaseSyncAdapter(session, "https://demo.cloudfunctions.net/haSyncDelta", "hh.c.sec")
        res = await adapter.sync(store)
        assert len(session.calls) == 2
        assert len(session.calls[0]["json"]["push"]["recipes"]) == 100
        assert len(session.calls[1]["json"]["push"]["recipes"]) == 5
        assert res["accepted"]["recipes"] == 105

    asyncio.run(_run())
