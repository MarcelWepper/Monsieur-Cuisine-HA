"""IHateCooking's Firebase is the source for recipes; the Lidl account is a copy of it.

``export_to_lidl`` writes Firebase recipes into the account as private recipes.
``remember`` does the reverse bookkeeping for recipes saved through Home Assistant,
so that they reach Firebase complete. ``remote.recipe_id`` links the two.
"""

from __future__ import annotations

import logging
from typing import TYPE_CHECKING, Any

import aiohttp

from .firebase_sync import _parse_timestamp_ms, _now_ms, ha_recipe_to_firebase, recipe_from_doc
from .mcbridge.client import McApiError
from .mcbridge.cover import default_cover
from .mcbridge.payload import STATUS_DRAFT, STATUS_PRIVATE, build_payload

if TYPE_CHECKING:
    from homeassistant.core import HomeAssistant

    from .kitchen_store import KitchenStore

_LOGGER = logging.getLogger(__name__)

# Few per cycle: the manufacturer's API is not ours to hammer.
BATCH = 3
# So many tries in a row, then a pause that grows from an hour to a day.
MAX_FAILURES = 3
HOUR_MS = 3_600_000
MAX_PAUSE_HOURS = 24
# Raised when a fix makes recipes worth another try that had been given up on.
REVISION = 2
_ERRORS = (McApiError, ValueError, KeyError, TypeError, aiohttp.ClientError, TimeoutError)
_IMAGE_FIELDS = (("details", "detailsImage"), ("thumbnail", "thumbnail"))


def _media_id(image: Any) -> Any:
    """As recipe_edit.media_id; that module needs Home Assistant, this one stays testable without."""
    image = image if isinstance(image, dict) else {}
    return (image.get("landscapeMedia") or {}).get("id") or image.get("landscapeMediaId")


def linked_id(rec: dict[str, Any]) -> int | None:
    remote = rec.get("remote")
    if not isinstance(remote, dict) or remote.get("provider") != "lidl":
        return None
    recipe_id = remote.get("recipe_id")
    return recipe_id if isinstance(recipe_id, int) else None


def _failures(rec: dict[str, Any]) -> int:
    return int(rec.get("lidlExportFailures") or 0) if rec.get("lidlExportRevision") == REVISION else 0


def _failed(rec: dict[str, Any]) -> dict[str, Any]:
    """The bookkeeping after one more failed export."""
    failures = _failures(rec) + 1
    pause = min(2 ** min(failures - MAX_FAILURES, 10), MAX_PAUSE_HOURS) * HOUR_MS if failures >= MAX_FAILURES else 0
    return {"lidlExportFailures": failures, "lidlExportRevision": REVISION, "lidlExportRetryMs": _now_ms() + pause}


def is_due(rec: dict[str, Any]) -> bool:
    """Waits for its export and is not pausing after failed tries."""
    if _failures(rec) >= MAX_FAILURES and int(rec.get("lidlExportRetryMs") or 0) > _now_ms():
        return False
    return is_waiting(rec)


def is_waiting(rec: dict[str, Any]) -> bool:
    """Came from Firebase, is complete, and is new or changed since the last export."""
    # Catalogue recipes are the manufacturer's: they are never written.
    if not rec.get("firebaseId") or rec.get("lidlCatalogue"):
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
    # The account returns pictures in another shape than it accepts: send their ids back.
    images = {field: _media_id(stored.get(field)) for _, field in _IMAGE_FIELDS}
    if not all(images.values()):
        cover = await hass.async_add_executor_job(default_cover)
        images = {field: await client.upload_cover(cover[role], role) for role, field in _IMAGE_FIELDS}
    for field, image in images.items():
        payload[field] = {"landscapeMediaId": image, "portraitMediaId": None,
                          "portraitIsAiGenerated": False, "landscapeIsAiGenerated": False}
    await client.update_recipe(recipe_id, payload)


async def _mark(store: KitchenStore, key: str, **fields: Any) -> None:
    async with store._lock:
        data = await store._ensure()
        if key in data["recipes"]:
            data["recipes"][key].update(fields)
            await store._save()


async def export_to_lidl(hass: HomeAssistant, client: Any, store: KitchenStore) -> int:
    """Write up to ``BATCH`` new or changed Firebase recipes into the Lidl account.

    A recipe that someone wants to send to the Smart goes alone and without a pause: the app waits
    only a minute, and the others follow with the next poll (H031).
    """
    wanted = getattr(store, "export_first", None)
    async with store._lock:
        data = await store._ensure()
        due = [(key, dict(rec)) for key, rec in data["recipes"].items()
               if (is_due(rec) if wanted is None else rec.get("firebaseId") == wanted and is_waiting(rec))][:BATCH]
    written = 0
    for key, rec in due:
        try:
            await _write(hass, client, rec, store, key)
        except _ERRORS as err:
            _LOGGER.warning("MC export: could not write recipe %s to the account: %s", key, err)
            await _mark(store, key, **_failed(rec))
            continue
        await _mark(store, key, lidlExportedMs=int(rec.get("updatedAtMs") or _now_ms()), lidlExportFailures=0,
                    lidlSeenUpdated=None)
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
        if old.get("firebaseCollections"):
            data["recipes"][key]["firebaseCollections"] = old["firebaseCollections"]
        await store._save()


FAVOURITES = "Favoriten"


async def _saved_lists(client: Any) -> dict[int, list[str]]:
    """Recipe id to the names of the account's lists it is in, favourites included."""
    names: list[tuple[int, str]] = [(0, FAVOURITES)]
    names += [(int(item["id"]), str(item.get("name") or "").strip()[:60])
              for item in await client.list_custom_lists() if item.get("id")]
    found: dict[int, list[str]] = {}
    for list_id, name in names:
        for page in range(1, 11):
            answer = await client.list_recipes_in_list(list_id=list_id, page=page, page_size=30)
            rows = answer.get("bookmarks", answer.get("recipes")) or []
            for row in rows:
                recipe = row.get("recipe", row) if isinstance(row, dict) else {}
                if recipe.get("id") is not None and name:
                    found.setdefault(int(recipe["id"]), []).append(name)
            if not rows or page >= int(answer.get("totalPage") or 1):
                break
    return found


async def _label(store: KitchenStore, recipe_id: int, lists: list[str]) -> bool:
    """A recipe already here keeps its content; only its lists are noted and it is sent again."""
    async with store._lock:
        data = await store._ensure()
        rec = next((r for r in data["recipes"].values() if linked_id(r) == recipe_id and r.get("firebaseId")), None)
        if rec is None:
            return False
        if rec.get("firebaseCollections", []) == lists[:20]:
            return True
        waiting = is_waiting(rec)
        rec["firebaseCollections"] = lists[:20]
        rec["updatedAtMs"] = _now_ms()
        if not waiting:
            rec["lidlExportedMs"] = rec["updatedAtMs"]
        await store._save()
        return True


async def import_own_recipes(client: Any, store: KitchenStore, *, restore: bool = True) -> dict[str, int]:
    """Take over the account's own recipes and everything saved in favourites and lists."""
    own: list[int] = []
    for page in range(1, 11):
        answer = await client.list_own_recipes(query="", page=page, size=30)
        rows = answer.get("recipes") or []
        own.extend(int(row["id"]) for row in rows if row.get("id") is not None)
        if not rows or len(own) >= int(answer.get("total") or 0):
            break
    lists = await _saved_lists(client)
    async with store._lock:
        data = await store._ensure()
        removed = set() if restore else set(data.get("lidl_removed") or [])
        gone = [linked_id(r) for r in data["recipes"].values()
                if r.get("firebaseCollections") and linked_id(r) not in lists]
    for recipe_id in gone:  # taken off all lists over there
        if recipe_id is not None:
            await _label(store, recipe_id, [])
    imported = updated = empty = failed = 0
    for recipe_id in dict.fromkeys([*own, *lists]):
        if recipe_id in removed:
            continue  # deleted in the app; the automatic run does not bring it back
        if await _label(store, recipe_id, lists.get(recipe_id, [])):
            updated += 1
            continue
        try:
            mine = recipe_id in own
            stored = await (client.get_own_recipe(recipe_id) if mine else client.get_recipe(recipe_id, web=True))
            doc = ha_recipe_to_firebase({**stored, "id": recipe_id})
            if not doc["ingredients"] and not doc["steps"]:
                empty += 1
                continue
            await remember(store, {**stored, "id": recipe_id})
            if not mine:
                await _mark(store, str(recipe_id), lidlCatalogue=True, firebaseSource="lidl")
            await _label(store, recipe_id, lists.get(recipe_id, []))
            imported += 1
        except _ERRORS as err:
            _LOGGER.warning("MC import: recipe %s not read: %s", recipe_id, err)
            failed += 1
    return {"total": imported + updated + empty + failed, "imported": imported, "updated": updated,
            "empty": empty, "failed": failed}


async def _skip(store: KitchenStore, recipe_id: int, stamp: str) -> None:
    """Leave a recipe alone for an hour, unless it changes in the account before."""
    async with store._lock:
        data = await store._ensure()
        data.setdefault("lidl_skipped", {})[str(recipe_id)] = {"stamp": stamp, "until": _now_ms() + HOUR_MS}
        await store._save()


async def refresh_from_lidl(client: Any, store: KitchenStore) -> int:
    """Take over own recipes that are new or were changed in the account since the last look.

    If the app changed the same recipe too, the newer change wins.
    """
    rows: list[dict[str, Any]] = []
    for page in range(1, 11):
        answer = await client.list_own_recipes(query="", page=page, size=30)
        batch = answer.get("recipes") or []
        rows.extend(batch)
        if not batch or len(rows) >= int(answer.get("total") or 0):
            break
    fetch: list[tuple[int, str]] = []
    async with store._lock:
        data = await store._ensure()
        removed = set(data.get("lidl_removed") or [])
        # Empty drafts and unreadable recipes wait, or they would take the places of the others (H031).
        now, known = _now_ms(), {str(row.get("id")) for row in rows}
        skipped = {key: skip for key, skip in (data.get("lidl_skipped") or {}).items()
                   if key in known and skip["until"] > now}
        data["lidl_skipped"] = skipped
        for row in rows:
            if row.get("id") is None:
                continue
            recipe_id, stamp = int(row["id"]), str(row.get("lastUpdated") or "")
            rec = next((r for r in data["recipes"].values() if linked_id(r) == recipe_id), None)
            if recipe_id in removed or (skipped.get(str(recipe_id)) or {}).get("stamp") == stamp:
                continue
            if rec is None or not rec.get("firebaseId"):
                fetch.append((recipe_id, stamp))
            elif stamp and rec.get("lidlSeenUpdated") is None:
                rec["lidlSeenUpdated"] = stamp  # first look: remember, take nothing over
            elif stamp and stamp != rec["lidlSeenUpdated"]:
                if is_waiting(rec) and int(rec.get("updatedAtMs") or 0) > _parse_timestamp_ms(stamp):
                    rec["lidlSeenUpdated"] = stamp  # the app is newer and gets written next
                else:
                    fetch.append((recipe_id, stamp))
        await store._save()
    taken = 0
    for recipe_id, stamp in fetch[:BATCH]:
        try:
            stored = {**await client.get_own_recipe(recipe_id), "id": recipe_id}
            doc = ha_recipe_to_firebase(stored)
            if not doc["ingredients"] and not doc["steps"]:
                await _skip(store, recipe_id, stamp)
                continue
            await remember(store, stored)
        except _ERRORS as err:
            _LOGGER.warning("MC sync: recipe %s not read: %s", recipe_id, err)
            await _skip(store, recipe_id, stamp)
            continue
        async with store._lock:
            data = await store._ensure()
            for rec in data["recipes"].values():
                if linked_id(rec) == recipe_id:
                    rec["lidlSeenUpdated"] = stamp
            await store._save()
        taken += 1
    return taken


async def forget(store: KitchenStore, recipe_id: int) -> None:
    """The account recipe was deleted in Home Assistant: remove it from Firebase too."""
    async with store._lock:
        data = await store._ensure()
        for key, rec in list(data["recipes"].items()):
            if linked_id(rec) == recipe_id:
                data["recipes"].pop(key)
                data["tombstones"]["recipes"][str(rec.get("firebaseId") or key)] = _now_ms()
                await store._save()
