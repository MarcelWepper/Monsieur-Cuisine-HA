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
from datetime import date, datetime, timezone
import hashlib
from pathlib import Path
import re
from typing import Any, Protocol

from homeassistant.core import HomeAssistant
from homeassistant.helpers.storage import Store

from .const import COVER_PATH, DOMAIN
from .mcbridge.account import search_key
from .mcbridge.client import McApiError, McClient
from .mcbridge.payload import STATUS_PRIVATE, plain

_COVER_ID_RE = re.compile(r"^[0-9a-f]{24}$")
_MAX_HISTORY = 500
_MAX_NOTE_LEN = 2000


def _now_iso() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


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
        "lists": {          # str(list_id) -> {"id": int, "name": str, "seqNo": int, "items": [int]}
            "0": {"id": 0, "name": "default", "seqNo": 0, "items": []},
        },
        "planner": [],      # [{"id": int, "recipeId": int, "plannedTime": "YYYY-MM-DD 00:00:00"}]
        "notes": {},        # str(recipe_id) -> {"note": str, "rating": int | None, "cook_count": int, "last_cooked": str | None}
        "history": [],      # [{"recipe_id": int, "title": str, "cooked_at": str}]
        "covers": {},       # str(media_id) -> cover_url
    }


class KitchenStore:
    """Persistent Local-First store for one Monsieur Cooking config entry."""

    def __init__(self, hass: HomeAssistant, entry_id: str) -> None:
        self.hass = hass
        self.entry_id = entry_id
        self._lock = asyncio.Lock()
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
                base["lists"].setdefault("0", {"id": 0, "name": "default", "seqNo": 0, "items": []})
            self._data = base
        return self._data

    async def _save(self) -> None:
        if self._data is not None:
            await self._store.async_save(self._data)

    def _alloc_id(self, data: dict[str, Any]) -> int:
        nid = int(data.get("next_id", 1000))
        data["next_id"] = nid + 1
        return nid

    # --- Notes, Ratings & Cooking History (available in BOTH Local & Lidl modes) ---

    async def get_note(self, recipe_id: int | str) -> dict[str, Any]:
        async with self._lock:
            data = await self._ensure()
            entry = data["notes"].get(str(recipe_id))
            return dict(entry) if isinstance(entry, dict) else {"note": "", "rating": None, "cook_count": 0, "last_cooked": None}

    async def set_note(self, recipe_id: int | str, *, note: str | None = None, rating: int | None = None) -> dict[str, Any]:
        async with self._lock:
            data = await self._ensure()
            key = str(recipe_id)
            cur = dict(data["notes"].get(key) or {"note": "", "rating": None, "cook_count": 0, "last_cooked": None})
            if note is not None:
                cur["note"] = note.strip()[:_MAX_NOTE_LEN]
            if rating is not None:
                if rating < 0 or rating > 5:
                    raise ValueError("Rating must be between 0 and 5")
                cur["rating"] = None if rating == 0 else int(rating)
            data["notes"][key] = cur
            await self._save()
            return dict(cur)

    async def record_cook(self, recipe_id: int, title: str) -> dict[str, Any]:
        async with self._lock:
            data = await self._ensure()
            now = _now_iso()
            key = str(recipe_id)
            cur = dict(data["notes"].get(key) or {"note": "", "rating": None, "cook_count": 0, "last_cooked": None})
            cur["cook_count"] = int(cur.get("cook_count") or 0) + 1
            cur["last_cooked"] = now
            data["notes"][key] = cur
            history: list[dict[str, Any]] = list(data.get("history") or [])
            history.append({"recipe_id": recipe_id, "title": title, "cooked_at": now})
            data["history"] = history[-_MAX_HISTORY:]
            await self._save()
            return dict(cur)

    async def all_notes(self) -> dict[str, dict[str, Any]]:
        async with self._lock:
            data = await self._ensure()
            return {k: dict(v) for k, v in data["notes"].items() if isinstance(v, dict)}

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

    def localized(self, language: str) -> LocalMcClient:
        return LocalMcClient(self.store, language=language)

    async def get_devices(self) -> list[dict[str, Any]]:
        return []

    async def get_shopping_list(self) -> dict[str, Any]:
        return {"shoppingListRecipes": [], "shoppingListCustomItems": []}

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
            rec["status"] = rec.get("status") or STATUS_PRIVATE
            rec["lastUpdated"] = _now_iso()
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
            for field in ("detailsImage", "thumbnail"):
                if field in rec:
                    rec[field] = self._resolve_cover(data, rec[field])
            data["recipes"][key] = rec
            await self.store._save()
            return dict(rec)

    async def delete_recipe(self, recipe_id: int) -> None:
        async with self.store._lock:
            data = await self.store._ensure()
            data["recipes"].pop(str(recipe_id), None)
            for lst in data["lists"].values():
                lst["items"] = [i for i in lst.get("items", []) if i != recipe_id]
            data["planner"] = [p for p in data["planner"] if p.get("recipeId") != recipe_id]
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
            entry = {"id": lid, "name": clean, "seqNo": len(data["lists"]), "items": []}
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
            await self.store._save()
        return await self.list_custom_lists()

    async def delete_custom_list(self, list_id: int) -> list[dict[str, Any]]:
        if list_id == 0:
            raise ValueError("Cannot delete default favourites list")
        async with self.store._lock:
            data = await self.store._ensure()
            if str(list_id) not in data["lists"]:
                raise ValueError(f"No recipe list with id {list_id}")
            data["lists"].pop(str(list_id))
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
            for tid in translation_ids:
                if tid not in lst["items"]:
                    lst["items"].append(tid)
                if list_id != 0 and tid not in fav["items"]:
                    fav["items"].append(tid)
            await self.store._save()

    async def remove_recipes_from_list(self, translation_ids: list[int], list_id: int = 0) -> None:
        if not translation_ids:
            raise ValueError("No translation_ids provided")
        async with self.store._lock:
            data = await self.store._ensure()
            if list_id == 0:
                for lst in data["lists"].values():
                    lst["items"] = [i for i in lst.get("items", []) if i not in translation_ids]
            else:
                lst = data["lists"].get(str(list_id))
                if lst is None:
                    raise ValueError(f"No recipe list with id {list_id}")
                lst["items"] = [i for i in lst.get("items", []) if i not in translation_ids]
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

    async def get_weekly_planner(self, start: str, end: str) -> dict[str, Any]:
        start_day, end_day = start[:10], end[:10]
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
                        "recipe": dict(rec),
                    })
            return {"weeklyPlanner": rows}

    async def plan_recipe(self, recipe_id: int, day: date) -> dict[str, Any]:
        async with self.store._lock:
            data = await self.store._ensure()
            eid = self.store._alloc_id(data)
            row = {"id": eid, "recipeId": recipe_id, "plannedTime": f"{day.isoformat()} 00:00:00"}
            data["planner"].append(row)
            await self.store._save()
            return row

    async def change_planned(self, entries: list[dict[str, Any]]) -> None:
        async with self.store._lock:
            data = await self.store._ensure()
            by_id = {int(row["id"]): row for row in data["planner"]}
            for change in entries:
                eid = int(change["id"])
                if not change.get("status", True):
                    by_id.pop(eid, None)
                elif eid in by_id and change.get("plannedTime"):
                    by_id[eid]["plannedTime"] = str(change["plannedTime"])
            data["planner"] = list(by_id.values())
            await self.store._save()


class SyncAdapter(Protocol):
    """Pluggable external cooking app sync adapter (Lidl today, other apps later)."""

    name: str

    async def pull(self, store: KitchenStore, *, overwrite_local: bool = True) -> dict[str, int]:
        """Pull recipes from the external provider into Home Assistant's KitchenStore."""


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
                if existing and not overwrite_local:
                    continue
                remote_updated = str(row.get("lastUpdated") or "")
                if existing and str(existing.get("lastUpdated") or "") == remote_updated:
                    continue
                data["recipes"][key] = {**row, "remote": {"provider": self.name, "recipe_id": rid}}
                synced += 1
            if synced:
                await store._save()
        return {"synced_recipes": synced, "total_remote": len(rows)}


async def sync_from_lidl(
    store: KitchenStore, remote: McClient, *, overwrite_local: bool = True
) -> dict[str, int]:
    """Pull own recipes from a connected Lidl account into KitchenStore."""
    return await LidlSyncAdapter(remote).pull(store, overwrite_local=overwrite_local)
