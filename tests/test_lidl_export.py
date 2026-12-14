"""Firebase is the recipe source; the Lidl account gets a copy, and bare titles stay out."""
from __future__ import annotations

import asyncio
import sys
from typing import Any

import test_firebase_sync as base

KS, FS = base.KS, base.FS


def _export_module() -> Any:
    name = "mc_unit_pkg.lidl_export"
    if name not in sys.modules:
        import importlib.util

        for sub in ("mcbridge.cover", "lidl_export"):
            full = f"mc_unit_pkg.{sub}"
            path = base.COMPONENT.joinpath(*sub.split(".")).with_suffix(".py")
            spec = importlib.util.spec_from_file_location(full, path)
            assert spec and spec.loader
            module = importlib.util.module_from_spec(spec)
            sys.modules[full] = module
            spec.loader.exec_module(module)
    return sys.modules[name]


class _Hass:
    async def async_add_executor_job(self, func: Any, *args: Any) -> Any:
        return {"details": b"d", "thumbnail": b"t"}


class _Account:
    language = "de-DE"

    def __init__(self, fail_update: bool = False) -> None:
        self.created = 0
        self.updated: list[dict[str, Any]] = []
        self.fail_update = fail_update

    async def create_recipe(self, payload: dict[str, Any]) -> dict[str, Any]:
        self.created += 1
        return {"id": 900}

    async def get_own_recipe(self, recipe_id: int) -> dict[str, Any]:
        return {"id": recipe_id}

    async def upload_cover(self, image: bytes, role: str) -> int:
        return 1

    async def update_recipe(self, recipe_id: int, payload: dict[str, Any]) -> None:
        if self.fail_update:
            raise ValueError("refused")
        self.updated.append(payload)


def _app_recipe(**extra: Any) -> dict[str, Any]:
    doc = {
        "id": "r1", "title": "Bauerntopf", "servings": 4, "totalMinutes": 30, "source": "own",
        "ingredients": [{"amount": "500", "unit": "g", "name": "Kartoffeln"}],
        "steps": [{"text": "Alles kochen."}], "updatedAtMs": 1_797_000_000_000,
    }
    return {**FS.firebase_recipe_to_ha(doc, local_id=7), **extra}


def _store(recipes: dict[str, Any]) -> Any:
    store = KS.KitchenStore(None, "e1")

    async def fill() -> None:
        data = await store._ensure()
        data["recipes"].update(recipes)

    asyncio.run(fill())
    return store


def test_exports_once_and_again_only_after_a_change() -> None:
    export = _export_module()
    store, account = _store({"7": _app_recipe()}), _Account()
    assert asyncio.run(export.export_to_lidl(_Hass(), account, store)) == 1
    assert account.created == 1 and account.updated[0]["detailsImage"]["landscapeMediaId"] == 1
    assert asyncio.run(export.export_to_lidl(_Hass(), account, store)) == 0
    rec = asyncio.run(store._ensure())["recipes"]["7"]
    assert export.linked_id(rec) == 900
    rec["updatedAtMs"] = 1_797_000_100_000
    assert asyncio.run(export.export_to_lidl(_Hass(), account, store)) == 1
    assert account.created == 1, "a change updates, it never creates a second recipe"
    assert FS.ha_recipe_to_firebase(rec)["source"] == "own"


def test_failure_never_creates_twice_and_gives_up() -> None:
    export = _export_module()
    store, account = _store({"7": _app_recipe()}), _Account(fail_update=True)
    for _ in range(5):
        asyncio.run(export.export_to_lidl(_Hass(), account, store))
    assert account.created == 1
    assert asyncio.run(store._ensure())["recipes"]["7"]["lidlExportFailures"] == export.MAX_FAILURES


def test_imported_titles_are_neither_exported_nor_sent_to_firebase() -> None:
    export = _export_module()
    bare = {"id": 5, "name": "Nur ein Titel", "remote": {"provider": "lidl", "recipe_id": 5}, "updatedAtMs": 10}
    store = _store({"5": bare})
    assert asyncio.run(export.export_to_lidl(_Hass(), _Account(), store)) == 0
    adapter = FS.FirebaseSyncAdapter(None, "https://x.example/sync", "hh.conn.secretsecretsecretsecret")
    push, _ = adapter._collect_push(asyncio.run(store._ensure()), 0, 20)
    assert push["recipes"] == []


def test_a_recipe_saved_in_ha_reaches_firebase_complete_and_can_be_deleted() -> None:
    export = _export_module()
    store = _store({})
    saved = {**_app_recipe(), "id": 321}
    saved.pop("firebaseId")
    saved.pop("firebaseSource", None)
    asyncio.run(export.remember(store, saved))
    data = asyncio.run(store._ensure())
    adapter = FS.FirebaseSyncAdapter(None, "https://x.example/sync", "hh.conn.secretsecretsecretsecret")
    push, _ = adapter._collect_push(data, 0, 20)
    assert push["recipes"][0]["ingredients"] and push["recipes"][0]["steps"]
    assert push["recipes"][0]["source"] == "own"
    assert not export.is_due(data["recipes"]["321"]), "already in the account"
    asyncio.run(export.forget(store, 321))
    assert "321" in asyncio.run(store._ensure())["tombstones"]["recipes"]


def test_one_off_import_takes_own_recipes_over_completely_and_only_once() -> None:
    export = _export_module()
    full = {**_app_recipe(), "firebaseId": None, "firebaseSource": None}

    class Own(_Account):
        async def list_own_recipes(self, query: str = "", page: int = 1, size: int = 30) -> dict[str, Any]:
            return {"recipes": [{"id": 1}, {"id": 2}], "total": 2}

        async def get_own_recipe(self, recipe_id: int) -> dict[str, Any]:
            return {**full, "id": recipe_id} if recipe_id == 1 else {"id": recipe_id, "name": "leer"}

    store = _store({"1": {"id": 1, "name": "Titel", "remote": {"provider": "lidl", "recipe_id": 1}}})
    for _ in range(2):
        result = asyncio.run(export.import_own_recipes(Own(), store))
    assert result == {"total": 2, "imported": 1, "empty": 1, "failed": 0}
    data = asyncio.run(store._ensure())
    assert list(data["recipes"]) == ["1"], "no duplicates"
    assert not export.is_due(data["recipes"]["1"]), "never written back"
    adapter = FS.FirebaseSyncAdapter(None, "https://x.example/sync", "hh.conn.secretsecretsecretsecret")
    push, _ = adapter._collect_push(data, 0, 20)
    assert [r["title"] for r in push["recipes"]] and push["recipes"][0]["ingredients"]
