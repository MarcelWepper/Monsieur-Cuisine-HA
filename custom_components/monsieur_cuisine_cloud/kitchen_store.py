"""Local-First Kitchen Store for Monsieur Cooking (v2.0).

Stores recipes, custom lists/favourites, weekly planner entries, local covers,
personal notes/ratings, and cooking history directly in Home Assistant storage.
Exposes ``LocalMcClient`` with the same async interface as ``McClient`` so the
panel, editor, pantry matcher, calendar, todo, services and LLM tools work
without any cloud account — while ``sync_from_lidl`` lets a connected Monsieur
Cuisine / Lidl account act as a secondary sync adapter.
"""
from __future__ import annotations

import asyncio
from collections.abc import Callable
from datetime import date, datetime, timezone
import hashlib
from pathlib import Path
import re
import time
from typing import Any
from uuid import uuid4

from homeassistant.core import HomeAssistant
from homeassistant.helpers.storage import Store

from .const import COVER_PATH, DOMAIN
from .mcbridge.account import aisle, search_key
from .mcbridge.client import McApiError, McClient
from .mcbridge.local_list import ingredients_of
from .mcbridge.payload import STATUS_PRIVATE, plain
from .mcbridge.steps import portionsgroesse_waehlen

_COVER_ID_RE = re.compile(r"^[0-9a-f]{24}$")
_MAX_HISTORY = 500
_MAX_NOTE_LEN = 2000


def _now_iso() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _now_ms() -> int:
    return int(time.time() * 1000)


def new_shared_id() -> str:
    """An id for a new entry in the shared household.

    Local numbers start at 1000 in every installation, so they must not name a shared entry (H028).
    """
    return f"ha-{uuid4().hex}"


def _shared_id(data: dict[str, Any], kind: str, local_id: int) -> str:
    """A new shared id that the sync recognises as this local entry."""
    shared = new_shared_id()
    data["firebase_sync"]["id_map"][kind][shared] = local_id
    return shared


def _cover_dir(hass: HomeAssistant) -> Path:
    return Path(hass.config.path(".storage", f"{DOMAIN}_covers"))


async def save_cover_bytes(hass: HomeAssistant, image: bytes) -> str:
    """Persist a cover JPEG locally and return its 24-hex cover_id."""
    cover_id = hashlib.sha256(image).hexdigest()[:24]

    def _write() -> None:
        folder = _cover_dir(hass)
        folder.mkdir(parents=True, exist_ok=True)
        (folder / f"{cover_id}.jpg").write_bytes(image)

    await hass.async_add_executor_job(_write)
    return cover_id


async def read_cover_bytes(hass: HomeAssistant, cover_id: str) -> bytes | None:
    """Read a locally stored cover JPEG, returning None if invalid or missing."""
    if not _COVER_ID_RE.fullmatch(cover_id or ""):
        return None
    target = _cover_dir(hass) / f"{cover_id}.jpg"

    def _read() -> bytes | None:
        return target.read_bytes() if target.is_file() else None

    return await hass.async_add_executor_job(_read)


def _empty_state() -> dict[str, Any]:
    return {
        "next_id": 1000,
        "recipes": {},      # str(id) -> MC-compatible recipe dict
        "lists": {          # str(list_id) -> {"id": int, "name": str, "seqNo": int, "items": [int], "updatedAtMs": int}
            "0": {"id": 0, "name": "default", "seqNo": 0, "items": [], "updatedAtMs": 0},
        },
        "planner": [],      # [{"id": int, "recipeId": int, "plannedTime": "YYYY-MM-DD 00:00:00", "updatedAtMs": int}]
        "shopping": {},     # str(id) -> ShoppingItemSchema-compatible dict
        "notes": {},        # str(recipe_id) -> {"note": str, "rating": int | None, "cook_count": int, "last_cooked": str | None, "updatedAtMs": int}
        "history": [],      # [{"id": str, "recipe_id": int, "title": str, "cooked_at": str, "source": str}]
        "covers": {},       # str(media_id) -> cover_url
        "tombstones": {     # remote/local deletion records pushed on next delta sync
            "recipes": {},
            "lists": {},
            "planner": {},
        },
        "firebase_sync": {
            "last_sync_ms": 0,
            "all_pages_read": True,  # missing in stores written before H027
            "id_map": {
                "recipes": {},
                "lists": {"default": 0},
                "planner": {},
            },
        },
    }


class KitchenStore:
    """Persistent Local-First store for one Monsieur Cooking config entry."""

    def __init__(self, hass: HomeAssistant, entry_id: str) -> None:
        self.hass = hass
        self.entry_id = entry_id
        self._lock = asyncio.Lock()
        self.sync_lock = asyncio.Lock()  # one Firebase sync at a time; taken before _lock
        self.export_first: str | None = None  # app recipe that someone waits for (H031)
        self._store: Store[dict[str, Any]] = Store(
            hass, 1, f"{DOMAIN}.kitchen.{entry_id}", private=True, atomic_writes=True,
        )
        self._data: dict[str, Any] | None = None

    async def _ensure(self) -> dict[str, Any]:
        if self._data is None:
            loaded = await self._store.async_load()
            base = _empty_state()
            if isinstance(loaded, dict):
                base.update(loaded)
                base["lists"].setdefault("0", {"id": 0, "name": "default", "seqNo": 0, "items": [], "updatedAtMs": 0})
                if not isinstance(base.get("shopping"), dict):
                    base["shopping"] = {}
                tombstones = base.get("tombstones")
                if not isinstance(tombstones, dict):
                    tombstones = {}
                    base["tombstones"] = tombstones
                for key in ("recipes", "lists", "planner"):
                    tombstones.setdefault(key, {})
                fb = base.get("firebase_sync")
                if not isinstance(fb, dict):
                    fb = {}
                    base["firebase_sync"] = fb
                fb.setdefault("last_sync_ms", 0)
                id_map = fb.setdefault("id_map", {})
                id_map.setdefault("recipes", {})
                lists_map = id_map.setdefault("lists", {})
                lists_map.setdefault("default", 0)
                id_map.setdefault("planner", {})
            self._data = base
        return self._data

    async def _save(self) -> None:
        if self._data is not None:
            await self._store.async_save(self._data)

    def _alloc_id(self, data: dict[str, Any]) -> int:
        nid = int(data.get("next_id", 1000))
        while self._id_used(data, nid):
            nid += 1
        data["next_id"] = nid + 1
        return nid

    @staticmethod
    def _id_used(data: dict[str, Any], nid: int) -> bool:
        """Entries from the app can bring numbers of an earlier installation along (H028)."""
        key = str(nid)
        return (
            any(key in data[kind] for kind in ("recipes", "lists", "covers"))
            or any(row.get("id") == nid for row in data["planner"])
            or any(nid in known.values() for known in data["firebase_sync"]["id_map"].values())
        )

    @staticmethod
    def _note_key(data: dict[str, Any], recipe_id: int | str) -> str:
        """Notes belong to the stored recipe, also when it is asked for by its number in the Lidl account."""
        key = str(recipe_id)
        if key in data["recipes"]:
            return key
        return next(
            (stored for stored, rec in data["recipes"].items()
             if str((rec.get("remote") or {}).get("recipe_id")) == key), key)

    # --- Notes, Ratings & Cooking History (available in BOTH Local & Lidl modes) ---

    async def get_note(self, recipe_id: int | str) -> dict[str, Any]:
        async with self._lock:
            data = await self._ensure()
            entry = data["notes"].get(self._note_key(data, recipe_id)) or data["notes"].get(str(recipe_id))
            return dict(entry) if isinstance(entry, dict) else {"note": "", "rating": None, "cook_count": 0, "last_cooked": None}

    async def set_note(self, recipe_id: int | str, *, note: str | None = None, rating: int | None = None) -> dict[str, Any]:
        async with self._lock:
            data = await self._ensure()
            key = self._note_key(data, recipe_id)
            earlier = data["notes"].get(str(recipe_id))
            cur = dict(data["notes"].get(key) or earlier or {"note": "", "rating": None, "cook_count": 0, "last_cooked": None})
            if note is not None:
                cur["note"] = note.strip()[:_MAX_NOTE_LEN]
            if rating is not None:
                if rating < 0 or rating > 5:
                    raise ValueError("Rating must be between 0 and 5")
                cur["rating"] = None if rating == 0 else int(rating)
            cur["updatedAtMs"] = _now_ms()
            data["notes"].pop(str(recipe_id), None)
            data["notes"][key] = cur
            await self._save()
            return dict(cur)

    async def record_cook(self, recipe_id: int, title: str, *, source: str = "ha") -> dict[str, Any]:
        async with self._lock:
            data = await self._ensure()
            now = _now_iso()
            now_ms = _now_ms()
            key = self._note_key(data, recipe_id)
            earlier = data["notes"].get(str(recipe_id))
            cur = dict(data["notes"].get(key) or earlier or {"note": "", "rating": None, "cook_count": 0, "last_cooked": None})
            cur["cook_count"] = int(cur.get("cook_count") or 0) + 1
            cur["last_cooked"] = now
            cur["updatedAtMs"] = now_ms
            data["notes"].pop(str(recipe_id), None)
            data["notes"][key] = cur
            history: list[dict[str, Any]] = list(data.get("history") or [])
            history.append({
                "id": f"ha-{recipe_id}-{now_ms}",
                "recipe_id": recipe_id,
                "title": title,
                "cooked_at": now,
                "source": source,
            })
            data["history"] = history[-_MAX_HISTORY:]
            await self._save()
            return dict(cur)

    # --- Household Shopping List (generic, synced with Firebase; Bring!/Lidl stay in HA) ---

    async def list_shopping(self, *, include_deleted: bool = False) -> list[dict[str, Any]]:
        async with self._lock:
            data = await self._ensure()
            items = [
                dict(item)
                for item in data["shopping"].values()
                if isinstance(item, dict) and (include_deleted or not item.get("deleted"))
            ]
            items.sort(key=lambda x: (bool(x.get("checked")), str(x.get("name") or "").casefold()))
            return items

    async def upsert_shopping_item(
        self,
        item_id: str | None = None,
        *,
        name: str,
        amount: str = "",
        unit: str = "",
        category: str | None = None,
        checked: bool = False,
        recipe_id: str | None = None,
        source: str = "ha",
    ) -> dict[str, Any]:
        clean = name.strip()[:200]
        if not clean:
            raise ValueError("Shopping item name must not be empty")
        async with self._lock:
            data = await self._ensure()
            sid = (item_id or "").strip()[:120] or new_shared_id()
            entry: dict[str, Any] = {
                "id": sid,
                "name": clean,
                "amount": str(amount or "").strip()[:40],
                "unit": str(unit or "").strip()[:40],
                "checked": bool(checked),
                "source": source if source in ("app", "ha", "recipe") else "ha",
                "deleted": False,
                "updatedAtMs": _now_ms(),
            }
            if category:
                entry["category"] = str(category).strip()[:80]
            if recipe_id:
                entry["recipeId"] = str(recipe_id).strip()[:120]
            data["shopping"][sid] = entry
            await self._save()
            return dict(entry)

    async def set_shopping_checked(self, item_id: str, checked: bool) -> dict[str, Any]:
        async with self._lock:
            data = await self._ensure()
            item = data["shopping"].get(str(item_id))
            if not isinstance(item, dict) or item.get("deleted"):
                raise KeyError(f"Shopping item {item_id} not found")
            item["checked"] = bool(checked)
            item["updatedAtMs"] = _now_ms()
            await self._save()
            return dict(item)

    async def delete_shopping_item(self, item_id: str) -> bool:
        async with self._lock:
            data = await self._ensure()
            item = data["shopping"].get(str(item_id))
            if not isinstance(item, dict) or item.get("deleted"):
                return False
            item["deleted"] = True
            item["updatedAtMs"] = _now_ms()
            await self._save()
            return True

    async def history(self, limit: int = 30) -> list[dict[str, Any]]:
        async with self._lock:
            data = await self._ensure()
            rows: list[dict[str, Any]] = list(data.get("history") or [])
            return list(reversed(rows[-limit:]))


class LocalMcClient:
    """Drop-in local client implementing the McClient interface on top of KitchenStore."""

    def __init__(self, store: KitchenStore, language: str = "de-DE") -> None:
        self.store = store
        self.language = language
        self.skip_staples: Callable[[], bool] = lambda: False

    def localized(self, language: str) -> LocalMcClient:
        client = LocalMcClient(self.store, language=language)
        client.skip_staples = self.skip_staples
        return client

    async def get_devices(self) -> list[dict[str, Any]]:
        return []

    async def get_shopping_list(self) -> dict[str, Any]:
        items = await self.store.list_shopping()
        custom = [
            {
                "id": item["id"],
                "name": item["name"],
                "amount": item.get("amount") or "",
                "unit": item.get("unit") or "",
                "isTicked": bool(item.get("checked")),
            }
            for item in items
        ]
        return {"shoppingListRecipes": [], "shoppingListCustomItems": custom}

    async def add_custom_item(self, name: str, amount: str = "") -> None:
        try:
            await self.store.upsert_shopping_item(name=name, amount=amount)
        except ValueError as err:
            raise McApiError(400, 400, str(err)) from err

    async def tick_custom_item(self, item_id: Any, ticked: bool) -> None:
        try:
            await self.store.set_shopping_checked(str(item_id), ticked)
        except KeyError as err:
            raise McApiError(404, 404, str(err)) from err

    async def delete_custom_item(self, item_id: Any) -> None:
        if not await self.store.delete_shopping_item(str(item_id)):
            raise McApiError(404, 404, f"Shopping item {item_id} not found")

    async def add_shopping_recipe(self, recipe_id: int, serving_size_id: str) -> None:
        """Put the ingredients of a local recipe on the list as single items.

        The item ids are fixed per recipe and row, so adding a recipe again creates no duplicates.
        """
        recipe = await self.get_own_recipe(recipe_id)
        rows = ingredients_of(portionsgroesse_waehlen(recipe, None) or {})
        if not rows:
            raise McApiError(400, 400, f"Local recipe {recipe_id} has no ingredients")
        shared = str(recipe.get("firebaseId") or recipe_id)
        skip = self.skip_staples()
        for number, (amount, unit, name) in enumerate(rows):
            if skip and aisle(None, name) == "staples":
                continue
            await self.store.upsert_shopping_item(
                f"ha-r{shared}-{number}", name=name, amount=amount, unit=unit,
                recipe_id=recipe.get("firebaseId"), source="recipe")

    async def clear_shopping_list(self) -> None:
        for item in await self.store.list_shopping():
            await self.store.delete_shopping_item(item["id"])

    async def upload_cover(self, image: bytes, role: str) -> int:
        cover_id = await save_cover_bytes(self.store.hass, image)
        async with self.store._lock:
            data = await self.store._ensure()
            media_id = self.store._alloc_id(data)
            data["covers"][str(media_id)] = f"{COVER_PATH}/{cover_id}"
            await self.store._save()
            return media_id

    def _resolve_cover(self, data: dict[str, Any], value: Any) -> Any:
        if isinstance(value, int) and str(value) in data.get("covers", {}):
            return data["covers"][str(value)]
        return value

    async def list_own_recipes(self, page: int = 1, size: int = 50, query: str = "") -> dict[str, Any]:
        async with self.store._lock:
            data = await self.store._ensure()
            rows = list(data["recipes"].values())
        needle = search_key(query)
        if needle:
            rows = [r for r in rows if needle in search_key(plain(r.get("name") or r.get("title")))]
        rows.sort(key=lambda r: str(r.get("lastUpdated") or ""), reverse=True)
        total = len(rows)
        start = (page - 1) * size
        return {"recipes": rows[start:start + size], "total": total}

    async def get_own_recipe(self, recipe_id: int) -> dict[str, Any]:
        async with self.store._lock:
            data = await self.store._ensure()
            rec = data["recipes"].get(str(recipe_id))
            if rec is None:
                raise McApiError(404, 404, f"Local recipe {recipe_id} not found")
            return dict(rec)

    async def get_recipe(self, recipe_id: int, web: bool = False) -> dict[str, Any]:
        return await self.get_own_recipe(recipe_id)

    async def get_recipe_for_display(self, recipe_id: int) -> dict[str, Any]:
        return await self.get_own_recipe(recipe_id)

    async def search_catalog(self, query: str, page: int) -> dict[str, Any]:
        return {"recipes": [], "totalPage": 1}

    async def create_recipe(self, payload: dict[str, Any]) -> dict[str, Any]:
        async with self.store._lock:
            data = await self.store._ensure()
            rid = self.store._alloc_id(data)
            rec = dict(payload)
            rec["id"] = rid
            rec["translationId"] = rid
            rec["firebaseId"] = _shared_id(data, "recipes", rid)
            rec["status"] = rec.get("status") or STATUS_PRIVATE
            rec["lastUpdated"] = _now_iso()
            rec["updatedAtMs"] = _now_ms()
            for field in ("detailsImage", "thumbnail"):
                if field in rec:
                    rec[field] = self._resolve_cover(data, rec[field])
            data["recipes"][str(rid)] = rec
            await self.store._save()
            return dict(rec)

    async def update_recipe(self, recipe_id: int, payload: dict[str, Any]) -> dict[str, Any]:
        async with self.store._lock:
            data = await self.store._ensure()
            key = str(recipe_id)
            if key not in data["recipes"]:
                raise McApiError(404, 404, f"Local recipe {recipe_id} not found")
            rec = dict(data["recipes"][key])
            rec.update(payload)
            rec["id"] = recipe_id
            rec["translationId"] = recipe_id
            rec["lastUpdated"] = _now_iso()
            rec["updatedAtMs"] = _now_ms()
            for field in ("detailsImage", "thumbnail"):
                if field in rec:
                    rec[field] = self._resolve_cover(data, rec[field])
            data["recipes"][key] = rec
            await self.store._save()
            return dict(rec)

    async def trash_recipe(self, recipe_id: int) -> None:
        await self.delete_recipe(recipe_id)

    async def delete_recipe(self, recipe_id: int) -> None:
        async with self.store._lock:
            data = await self.store._ensure()
            now_ms = _now_ms()
            removed = data["recipes"].pop(str(recipe_id), None)
            if isinstance(removed, dict):
                remote_id = str(removed.get("firebaseId") or recipe_id)
                data["tombstones"]["recipes"][remote_id] = now_ms
            for lst in data["lists"].values():
                before = list(lst.get("items", []))
                after = [i for i in before if i != recipe_id]
                if len(after) != len(before):
                    lst["items"] = after
                    lst["updatedAtMs"] = now_ms
            kept_planner = []
            for p in data["planner"]:
                if p.get("recipeId") == recipe_id:
                    remote_pid = str(p.get("firebaseId") or p.get("id"))
                    data["tombstones"]["planner"][remote_pid] = now_ms
                else:
                    kept_planner.append(p)
            data["planner"] = kept_planner
            await self.store._save()

    # --- Lists & Favourites ---

    async def list_custom_lists(self) -> list[dict[str, Any]]:
        async with self.store._lock:
            data = await self.store._ensure()
            out = []
            for lst in sorted(data["lists"].values(), key=lambda x: (x.get("seqNo", 0), x.get("id", 0))):
                items = lst.get("items") or []
                cover = None
                for tid in items:
                    rec = data["recipes"].get(str(tid))
                    if rec and (rec.get("thumbnail") or rec.get("detailsImage")):
                        cover = rec.get("thumbnail") or rec.get("detailsImage")
                        break
                out.append({
                    "id": lst["id"],
                    "name": lst["name"],
                    "seqNo": lst.get("seqNo", 0),
                    "recipeCount": len(items),
                    "coverPhoto": cover,
                })
            return out

    async def create_custom_list(self, name: str) -> dict[str, Any]:
        clean = name.strip()
        if not clean or len(clean) > 50:
            raise ValueError("List name must be 1–50 characters")
        async with self.store._lock:
            data = await self.store._ensure()
            lid = self.store._alloc_id(data)
            entry = {"id": lid, "name": clean, "seqNo": len(data["lists"]), "items": [], "updatedAtMs": _now_ms(),
                     "firebaseId": _shared_id(data, "lists", lid)}
            data["lists"][str(lid)] = entry
            await self.store._save()
        lists = await self.list_custom_lists()
        created = next((item for item in lists if item["id"] == lid), {"id": lid, "name": clean})
        return {"created_list": created, "lists": lists}

    async def rename_custom_list(self, list_id: int, name: str) -> list[dict[str, Any]]:
        clean = name.strip()
        if list_id == 0 or not clean or len(clean) > 50:
            raise ValueError("Invalid list id or name")
        async with self.store._lock:
            data = await self.store._ensure()
            lst = data["lists"].get(str(list_id))
            if lst is None:
                raise ValueError(f"No recipe list with id {list_id}")
            lst["name"] = clean
            lst["updatedAtMs"] = _now_ms()
            await self.store._save()
        return await self.list_custom_lists()

    async def delete_custom_list(self, list_id: int) -> list[dict[str, Any]]:
        if list_id == 0:
            raise ValueError("Cannot delete default favourites list")
        async with self.store._lock:
            data = await self.store._ensure()
            if str(list_id) not in data["lists"]:
                raise ValueError(f"No recipe list with id {list_id}")
            removed = data["lists"].pop(str(list_id))
            remote_lid = str(removed.get("firebaseId") or list_id)
            data["tombstones"]["lists"][remote_lid] = _now_ms()
            await self.store._save()
        return await self.list_custom_lists()

    async def list_recipes_in_list(self, list_id: int = 0, page: int = 1, page_size: int = 30) -> dict[str, Any]:
        async with self.store._lock:
            data = await self.store._ensure()
            lst = data["lists"].get(str(list_id))
            if lst is None:
                raise ValueError(f"No recipe list with id {list_id}")
            tids = list(lst.get("items") or [])
            bookmarks = []
            for tid in tids:
                rec = data["recipes"].get(str(tid))
                if rec:
                    bookmarks.append({"translationId": tid, "recipe": dict(rec)})
        total = len(bookmarks)
        start = (page - 1) * page_size
        total_pages = max(1, (total + page_size - 1) // page_size)
        return {"bookmarks": bookmarks[start:start + page_size], "total": total, "currentPage": page, "totalPage": total_pages}

    async def add_recipes_to_list(self, translation_ids: list[int], list_id: int = 0) -> None:
        if not translation_ids:
            raise ValueError("No translation_ids provided")
        async with self.store._lock:
            data = await self.store._ensure()
            lst = data["lists"].get(str(list_id))
            if lst is None:
                raise ValueError(f"No recipe list with id {list_id}")
            fav = data["lists"]["0"]
            now_ms = _now_ms()
            for tid in translation_ids:
                if tid not in lst["items"]:
                    lst["items"].append(tid)
                    lst["updatedAtMs"] = now_ms
                if list_id != 0 and tid not in fav["items"]:
                    fav["items"].append(tid)
                    fav["updatedAtMs"] = now_ms
            await self.store._save()

    async def remove_recipes_from_list(self, translation_ids: list[int], list_id: int = 0) -> None:
        if not translation_ids:
            raise ValueError("No translation_ids provided")
        async with self.store._lock:
            data = await self.store._ensure()
            now_ms = _now_ms()
            if list_id == 0:
                for lst in data["lists"].values():
                    before = list(lst.get("items", []))
                    after = [i for i in before if i not in translation_ids]
                    if len(after) != len(before):
                        lst["items"] = after
                        lst["updatedAtMs"] = now_ms
            else:
                lst = data["lists"].get(str(list_id))
                if lst is None:
                    raise ValueError(f"No recipe list with id {list_id}")
                lst["items"] = [i for i in lst.get("items", []) if i not in translation_ids]
                lst["updatedAtMs"] = now_ms
            await self.store._save()

    async def bookmark_memberships(self) -> dict[int, list[int]]:
        async with self.store._lock:
            data = await self.store._ensure()
            out: dict[int, list[int]] = {}
            for lst in data["lists"].values():
                lid = int(lst["id"])
                for tid in lst.get("items") or []:
                    out.setdefault(int(tid), []).append(lid)
            return out

    async def favorite_recipes(self) -> list[dict[str, Any]]:
        res = await self.list_recipes_in_list(0, page=1, page_size=600)
        return [b["recipe"] for b in res["bookmarks"] if "recipe" in b]

    # --- Weekly Planner ---

    async def get_weekly_planner(self, start: str | int, end: str | int) -> dict[str, Any]:
        # The coordinator passes epoch seconds (planner_windows), services pass ISO days.
        def day_of(value: str | int) -> str:
            if isinstance(value, str):
                return value[:10]
            from homeassistant.util import dt as dt_util

            return dt_util.as_local(dt_util.utc_from_timestamp(value)).date().isoformat()

        start_day, end_day = day_of(start), day_of(end)
        async with self.store._lock:
            data = await self.store._ensure()
            rows = []
            for entry in data["planner"]:
                day = str(entry.get("plannedTime") or "")[:10]
                if start_day <= day <= end_day:
                    rec = data["recipes"].get(str(entry.get("recipeId"))) or {"id": entry.get("recipeId"), "name": ""}
                    rows.append({
                        "id": entry["id"],
                        "plannedTime": entry["plannedTime"],
                        # Own recipes carry a title, the planner's readers expect the cloud's name.
                        "recipe": {**rec, "name": rec.get("name") or rec.get("title") or ""},
                    })
            return {"weeklyPlanner": rows}

    async def plan_recipe(self, recipe_id: int, day: date) -> dict[str, Any]:
        async with self.store._lock:
            data = await self.store._ensure()
            eid = self.store._alloc_id(data)
            row = {"id": eid, "recipeId": recipe_id, "plannedTime": f"{day.isoformat()} 00:00:00", "updatedAtMs": _now_ms(),
                   "firebaseId": _shared_id(data, "planner", eid)}
            data["planner"].append(row)
            await self.store._save()
            return row

    async def change_planned(self, entries: list[dict[str, Any]]) -> None:
        async with self.store._lock:
            data = await self.store._ensure()
            now_ms = _now_ms()
            by_id = {int(row["id"]): row for row in data["planner"]}
            for change in entries:
                eid = int(change["id"])
                if not change.get("status", True):
                    removed = by_id.pop(eid, None)
                    if isinstance(removed, dict):
                        remote_pid = str(removed.get("firebaseId") or eid)
                        data["tombstones"]["planner"][remote_pid] = now_ms
                elif eid in by_id and change.get("plannedTime"):
                    by_id[eid]["plannedTime"] = str(change["plannedTime"])
                    by_id[eid]["updatedAtMs"] = now_ms
            data["planner"] = list(by_id.values())
            await self.store._save()


class LidlSyncAdapter:
    """Secondary sync adapter bridging a Lidl / Monsieur Cuisine account with KitchenStore."""

    name = "lidl"

    def __init__(self, remote: McClient) -> None:
        self.remote = remote

    async def pull(self, store: KitchenStore, *, overwrite_local: bool = True) -> dict[str, int]:
        """Pull own recipes from Lidl into KitchenStore.

        Preserves all local-only fields (notes, rating, cook_count, last_cooked).
        When ``overwrite_local`` is False (``local_primary`` mode), existing local
        recipes are kept untouched and only new remote recipes are imported.
        """
        first = await self.remote.list_own_recipes(query="", page=1, size=30)
        rows = list(first.get("recipes") or [])
        total_pages = min((int(first.get("total") or 0) + 29) // 30, 10)
        for page in range(2, total_pages + 1):
            batch = await self.remote.list_own_recipes(query="", page=page, size=30)
            rows.extend(batch.get("recipes") or [])

        synced = 0
        async with store._lock:
            data = await store._ensure()
            for row in rows:
                rid = row.get("id")
                if rid is None:
                    continue
                key = str(rid)
                existing = data["recipes"].get(key)
                # Written from Firebase (or saved here): Firebase is the source, leave it.
                if existing and existing.get("lidlExportedMs") is not None:
                    continue
                if any(
                    other != key and (rec.get("remote") or {}).get("recipe_id") == rid
                    for other, rec in data["recipes"].items()
                ):
                    continue
                if existing and not overwrite_local:
                    continue
                remote_updated = str(row.get("lastUpdated") or "")
                if existing and str(existing.get("lastUpdated") or "") == remote_updated:
                    continue
                data["recipes"][key] = {
                    **row,
                    "updatedAtMs": _now_ms(),
                    "remote": {"provider": self.name, "recipe_id": rid},
                }
                synced += 1
            if synced:
                await store._save()
        return {"synced_recipes": synced, "total_remote": len(rows)}


async def sync_from_lidl(
    store: KitchenStore, remote: McClient, *, overwrite_local: bool = True
) -> dict[str, int]:
    """Pull own recipes from a connected Lidl account into KitchenStore."""
    return await LidlSyncAdapter(remote).pull(store, overwrite_local=overwrite_local)
