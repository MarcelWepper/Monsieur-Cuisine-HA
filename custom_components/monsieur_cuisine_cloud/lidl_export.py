"""IHateCooking's Firebase is the source for recipes; the Lidl account is a copy of it.

``export_to_lidl`` writes Firebase recipes into the account as private recipes.
``remember`` does the reverse bookkeeping for recipes saved through Home Assistant,
so that they reach Firebase complete. ``remote.recipe_id`` links the two.
"""

from __future__ import annotations

import logging
from typing import TYPE_CHECKING, Any

import aiohttp

from .firebase_sync import _now_ms, ha_recipe_to_firebase, recipe_from_doc
from .mcbridge.client import McApiError
from .mcbridge.cover import default_cover
from .mcbridge.payload import STATUS_DRAFT, STATUS_PRIVATE, build_payload

if TYPE_CHECKING:
    from homeassistant.core import HomeAssistant

    from .kitchen_store import KitchenStore

_LOGGER = logging.getLogger(__name__)

# Few per cycle: the manufacturer's API is not ours to hammer.
BATCH = 3
MAX_FAILURES = 3
_ERRORS = (McApiError, ValueError, KeyError, TypeError, aiohttp.ClientError, TimeoutError)
_IMAGE_FIELDS = (("details", "detailsImage"), ("thumbnail", "thumbnail"))


def linked_id(rec: dict[str, Any]) -> int | None:
    remote = rec.get("remote")
    if not isinstance(remote, dict) or remote.get("provider") != "lidl":
        return None
    recipe_id = remote.get("recipe_id")
    return recipe_id if isinstance(recipe_id, int) else None


def is_due(rec: dict[str, Any]) -> bool:
    """Came from Firebase, is complete, and is new or changed since the last export."""
    if not rec.get("firebaseId") or int(rec.get("lidlExportFailures") or 0) >= MAX_FAILURES:
        return False
    exported = rec.get("lidlExportedMs")
    if exported is None:
        if linked_id(rec) is not None:
            return False  # imported from Lidl; never write it back
    elif int(rec.get("updatedAtMs") or 0) <= int(exported):
        return False
    doc = ha_recipe_to_firebase(rec)
    return bool(doc["ingredients"] and doc["steps"])


async def _write(hass: HomeAssistant, client: Any, rec: dict[str, Any], store: KitchenStore, key: str) -> None:
    recipe = recipe_from_doc(ha_recipe_to_firebase(rec), language=client.language)
    # The manufacturer refuses a private recipe without both times.
    recipe.preparation_min = max(1, recipe.preparation_min)
    recipe.ready_in_min = max(recipe.preparation_min, recipe.ready_in_min)
    recipe_id = linked_id(rec)
    if recipe_id is None:
        recipe_id = (await client.create_recipe(build_payload(recipe, status=STATUS_DRAFT)))["id"]
        # Link at once: a later failure must never create the recipe a second time.
        await _mark(store, key, remote={"provider": "lidl", "recipe_id": recipe_id}, lidlExportedMs=0)
    stored = await client.get_own_recipe(recipe_id)
    payload = build_payload(recipe, status=STATUS_PRIVATE, existing=stored)
    images = {field: stored[field] for _, field in _IMAGE_FIELDS if stored.get(field)}
    if len(images) < len(_IMAGE_FIELDS):
        cover = await hass.async_add_executor_job(default_cover)
        for role, field in _IMAGE_FIELDS:
            images[field] = {
                "landscapeMediaId": await client.upload_cover(cover[role], role),
                "portraitMediaId": None,
                "portraitIsAiGenerated": False,
                "landscapeIsAiGenerated": False,
            }
    payload.update(images)
    await client.update_recipe(recipe_id, payload)


async def _mark(store: KitchenStore, key: str, **fields: Any) -> None:
    async with store._lock:
        data = await store._ensure()
        if key in data["recipes"]:
            data["recipes"][key].update(fields)
            await store._save()


async def export_to_lidl(hass: HomeAssistant, client: Any, store: KitchenStore) -> int:
    """Write up to ``BATCH`` new or changed Firebase recipes into the Lidl account."""
    async with store._lock:
        data = await store._ensure()
        due = [(key, dict(rec)) for key, rec in data["recipes"].items() if is_due(rec)][:BATCH]
    written = 0
    for key, rec in due:
        try:
            await _write(hass, client, rec, store, key)
        except _ERRORS as err:
            _LOGGER.warning("MC export: could not write recipe %s to the account: %s", key, err)
            await _mark(store, key, lidlExportFailures=int(rec.get("lidlExportFailures") or 0) + 1)
            continue
        await _mark(store, key, lidlExportedMs=int(rec.get("updatedAtMs") or _now_ms()), lidlExportFailures=0)
        written += 1
    return written


async def remember(store: KitchenStore, stored: dict[str, Any]) -> None:
    """Keep the complete recipe just saved in the account, for the next Firebase sync."""
    recipe_id = int(stored["id"])
    async with store._lock:
        data = await store._ensure()
        key = next((k for k, r in data["recipes"].items() if linked_id(r) == recipe_id), str(recipe_id))
        old = data["recipes"].get(key) or {}
        now = _now_ms()
        data["recipes"][key] = {
            **stored,
            "id": old.get("id", recipe_id),
            "firebaseId": old.get("firebaseId") or str(recipe_id),
            "firebaseSource": old.get("firebaseSource") or "own",
            "remote": {"provider": "lidl", "recipe_id": recipe_id},
            "updatedAtMs": now,
            "lidlExportedMs": now,
        }
        await store._save()


async def import_own_recipes(client: Any, store: KitchenStore) -> dict[str, int]:
    """One-off: take the account's own recipes over completely, so that they reach Firebase."""
    ids: list[int] = []
    for page in range(1, 11):
        answer = await client.list_own_recipes(query="", page=page, size=30)
        rows = answer.get("recipes") or []
        ids.extend(int(row["id"]) for row in rows if row.get("id") is not None)
        if not rows or len(ids) >= int(answer.get("total") or 0):
            break
    imported = empty = failed = 0
    for recipe_id in ids:
        try:
            stored = await client.get_own_recipe(recipe_id)
            doc = ha_recipe_to_firebase({**stored, "id": recipe_id})
            if not doc["ingredients"] and not doc["steps"]:
                empty += 1
                continue
            await remember(store, {**stored, "id": recipe_id})
            imported += 1
        except _ERRORS as err:
            _LOGGER.warning("MC import: recipe %s not read: %s", recipe_id, err)
            failed += 1
    return {"total": len(ids), "imported": imported, "empty": empty, "failed": failed}


async def forget(store: KitchenStore, recipe_id: int) -> None:
    """The account recipe was deleted in Home Assistant: remove it from Firebase too."""
    async with store._lock:
        data = await store._ensure()
        for key, rec in list(data["recipes"].items()):
            if linked_id(rec) == recipe_id:
                data["recipes"].pop(key)
                data["tombstones"]["recipes"][str(rec.get("firebaseId") or key)] = _now_ms()
                await store._save()
