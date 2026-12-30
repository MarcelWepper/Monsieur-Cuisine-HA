"""Bidirectional delta sync adapter between Home Assistant's KitchenStore and IHateCooking Firebase.

Works alongside ``LidlSyncAdapter`` while keeping a
strict boundary:

- Home Assistant owns Bring! and Lidl / Monsieur Cuisine device & appliance logic.
- IHateCooking's Firebase backend (``haSyncDelta``) exchanges only generic household
  cooking data (recipes, lists, planner, shopping, notes, history) authenticated via
  the scoped Bearer token created by ``haCreateConnector``
  (``<householdId>.<connectorId>.<rawSecret>``).
"""
from __future__ import annotations

from datetime import datetime, timezone
import hashlib
import logging
import re
import time
from typing import Any
from urllib.parse import urlparse

import aiohttp

from .kitchen_store import KitchenStore, _MAX_HISTORY
from .mcbridge.models import (
    COMPLEXITY_DE,
    COMPLEXITY_EN,
    Ingredient,
    IngredientGroup,
    MachineSetting,
    Recipe,
    Step,
)
from .mcbridge.local_list import ingredients_of
from .mcbridge.payload import STATUS_PRIVATE, build_payload, clip, plain
from .mcbridge.steps import portionsgroesse_waehlen

_LOGGER = logging.getLogger(__name__)

# Batch limits enforced by IHateCooking's HaSyncDeltaRequestSchema (Zod).
MAX_PUSH_RECIPES = 100
MAX_PUSH_LISTS = 100
MAX_PUSH_PLANNER = 200
MAX_PUSH_SHOPPING = 200
MAX_PUSH_NOTES = 200
MAX_PUSH_HISTORY = 200
# Stops a pull that never ends. Far above any household: a page holds up to 200 entries per collection.
MAX_PULL_PAGES = 200
# The app keeps the time of the change when it sends it later (no network in the shop), so each pull reaches
# back a little, and a few times a day further back (H028).
PULL_OVERLAP_MS = 60 * 60 * 1000
LOOK_BACK_MS = 7 * 24 * 60 * 60 * 1000
LOOK_BACK_EVERY_MS = 6 * 60 * 60 * 1000

_DEFAULT_TIMEOUT = aiohttp.ClientTimeout(total=30)
_DAY_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
_VALID_RECIPE_SOURCES = frozenset({"own", "url", "photo_scan", "lidl", "friend"})
_VALID_VISIBILITIES = frozenset({"household", "friends", "link"})
_VALID_MEAL_TYPES = frozenset({"lunch", "dinner", "other"})
_VALID_SHOPPING_SOURCES = frozenset({"app", "ha", "recipe"})

_DIFFICULTY_BY_COMPLEXITY: dict[int, str] = {
    COMPLEXITY_DE["einfach"]: "easy",
    COMPLEXITY_DE["mittel"]: "medium",
    COMPLEXITY_DE["schwer"]: "hard",
    COMPLEXITY_EN["easy"]: "easy",
    COMPLEXITY_EN["medium"]: "medium",
    COMPLEXITY_EN["difficult"]: "hard",
}
_COMPLEXITY_BY_DIFFICULTY_DE: dict[str, int] = {
    "easy": COMPLEXITY_DE["einfach"],
    "medium": COMPLEXITY_DE["mittel"],
    "hard": COMPLEXITY_DE["schwer"],
}
_COMPLEXITY_BY_DIFFICULTY_EN: dict[str, int] = {
    "easy": COMPLEXITY_EN["easy"],
    "medium": COMPLEXITY_EN["medium"],
    "hard": COMPLEXITY_EN["difficult"],
}


class FirebaseSyncError(Exception):
    """Raised when a delta sync call to IHateCooking's haSyncDelta endpoint fails."""


class FirebaseRejectedError(FirebaseSyncError):
    """Raised when the endpoint refuses what was sent (400): the next try would fail the same way."""


class FirebaseAuthError(FirebaseSyncError):
    """Raised when the connector Bearer token is invalid, revoked, or rejected (401/403)."""


def validate_connector_token(token: str) -> bool:
    """Validate Bearer token shape ``<householdId>.<connectorId>.<rawSecret>``."""
    raw = (token or "").strip()
    if not raw or any(ch.isspace() for ch in raw):
        return False
    parts = raw.split(".")
    return len(parts) == 3 and all(len(part) >= 1 for part in parts)


DEFAULT_SYNC_URL = "https://europe-west3-ihatecooking-fb.cloudfunctions.net/haSyncDelta"
_SYNC_HOST_SUFFIX = ".cloudfunctions.net"


def validate_sync_url(url: str) -> bool:
    """Allow the project's Cloud Functions host over HTTPS (plus localhost/127.0.0.1 HTTP for the emulator).

    The Bearer connector token goes to this address, so no other host is accepted (H011).
    """
    raw = (url or "").strip()
    if not raw or len(raw) > 2000:
        return False
    parsed = urlparse(raw)
    if not parsed.netloc or parsed.username is not None or parsed.password is not None:
        return False
    try:
        port = parsed.port
    except ValueError:
        return False
    host = (parsed.hostname or "").lower()
    if parsed.scheme == "https":
        return host.endswith(_SYNC_HOST_SUFFIX) and len(host) > len(_SYNC_HOST_SUFFIX) and port in (None, 443)
    return parsed.scheme == "http" and host in ("localhost", "127.0.0.1")


def _now_ms() -> int:
    return int(time.time() * 1000)


def _clamp_int(value: Any, low: int, high: int, default: int) -> int:
    try:
        num = int(round(float(value)))
    except (TypeError, ValueError):
        return default
    return max(low, min(high, num))


def _parse_timestamp_ms(value: Any, default: int = 0) -> int:
    """Convert epoch ms, epoch seconds, or ISO-8601 string to integer milliseconds."""
    if isinstance(value, bool):
        return default
    if isinstance(value, (int, float)):
        num = int(value)
        if num <= 0:
            return default
        # Heuristic: values below 10^11 are seconds rather than milliseconds.
        return num * 1000 if num < 100_000_000_000 else num
    if isinstance(value, str):
        text = value.strip()
        if not text:
            return default
        if text.isdigit():
            return _parse_timestamp_ms(int(text), default)
        try:
            iso = text[:-1] + "+00:00" if text.endswith("Z") else text
            dt = datetime.fromisoformat(iso)
            if dt.tzinfo is None:
                dt = dt.replace(tzinfo=timezone.utc)
            return max(0, int(dt.timestamp() * 1000))
        except ValueError:
            return default
    return default


def _ms_to_iso(ms: int) -> str:
    dt = datetime.fromtimestamp(max(0, ms) / 1000.0, tz=timezone.utc)
    return dt.strftime("%Y-%m-%dT%H:%M:%SZ")


def _history_id(entry: dict[str, Any], cooked_ms: int) -> str:
    existing = str(entry.get("id") or "").strip()
    if existing:
        return clip(existing, 120)
    raw = f"{entry.get('recipe_id', '')}:{cooked_ms}:{entry.get('title', '')}"
    return f"ha-{hashlib.sha256(raw.encode('utf-8')).hexdigest()[:16]}"


# --- HA KitchenStore <-> IHateCooking haSyncDelta Mappers ---


def recipe_image(rec: dict[str, Any]) -> str | None:
    """The account's picture of a recipe: a public https address, or what the app sent before."""
    for field in ("detailsImage", "thumbnail"):
        candidate = rec.get(field)
        if isinstance(candidate, dict):
            media = candidate.get("landscapeMedia")
            candidate = media.get("url") if isinstance(media, dict) else candidate.get("landscape")
        if isinstance(candidate, str) and candidate.startswith("https://") and len(candidate) <= 1000:
            return candidate
    previous = rec.get("firebaseImageUrl")
    return previous if isinstance(previous, str) and previous.startswith("https://") else None


def ha_recipe_to_firebase(
    rec: dict[str, Any],
    *,
    firebase_id: str | None = None,
    fallback_updated_ms: int = 0,
) -> dict[str, Any]:
    """Convert an MC-compatible recipe dict from KitchenStore to RecipeSchema."""
    rid = rec.get("id")
    doc_id = clip(str(firebase_id or rec.get("firebaseId") or rid or "").strip(), 120)
    if not doc_id:
        raise ValueError("Recipe is missing an id")

    title = clip(plain(rec.get("title") or rec.get("name") or f"Recipe {doc_id}").strip(), 200)
    if not title:
        title = clip(f"Recipe {doc_id}", 200)

    ss = portionsgroesse_waehlen(rec, None) or {}

    servings = _clamp_int(ss.get("amount") or rec.get("servings"), 1, 100, 4)
    prep_min = _clamp_int(ss.get("preparationTime"), 0, 1440, 0)
    ready_raw = ss.get("readyInTime")
    total_min = _clamp_int(ready_raw if ready_raw else (prep_min or 30), 1, 2880, 30)

    comp_id = rec.get("complexityId")
    if comp_id is None and isinstance(rec.get("complexity"), dict):
        comp_id = rec["complexity"].get("id")
    difficulty = _DIFFICULTY_BY_COMPLEXITY.get(int(comp_id), "medium") if isinstance(comp_id, int) else "medium"

    ingredients: list[dict[str, Any]] = []
    raw_groups = ss.get("ingredientGroups")
    groups = raw_groups if isinstance(raw_groups, list) else []
    nested_groups = [
        group for group in groups
        if isinstance(group, dict) and isinstance(group.get("ingredients"), list) and group["ingredients"]
    ]
    if nested_groups:
        for group in nested_groups:
            group_name = clip(plain(group.get("name") or "").strip(), 100)
            for ing in group.get("ingredients") or []:
                if not isinstance(ing, dict):
                    continue
                name = clip(plain(ing.get("name") or "").strip(), 200)
                if not name:
                    continue
                item: dict[str, Any] = {
                    "amount": clip(plain(ing.get("amount") or "").strip(), 40),
                    "unit": clip(plain(ing.get("unit") or "").strip(), 40),
                    "name": name,
                }
                if group_name:
                    item["group"] = group_name
                ingredients.append(item)
                if len(ingredients) >= 200:
                    break
            if len(ingredients) >= 200:
                break
    else:
        flat_rows = ingredients_of(ss)
        flat_ingredients = ss.get("ingredients")
        group_names: dict[str, str] = {}
        for group in groups:
            if not isinstance(group, dict) or group.get("id") is None:
                continue
            group_name = clip(plain(group.get("name") or "").strip(), 100)
            if group_name:
                group_names[str(group["id"])] = group_name
        aligned_flat_rows = (
            flat_ingredients
            if isinstance(flat_ingredients, list)
            and len(flat_ingredients) == len(flat_rows)
            and all(isinstance(ing, dict) for ing in flat_ingredients)
            else []
        )
        for index, (amount, unit, name) in enumerate(flat_rows):
            item = {"amount": clip(amount, 40), "unit": clip(unit, 40), "name": clip(name, 200)}
            if aligned_flat_rows:
                group_id = aligned_flat_rows[index].get("ingredientGroupId")
                row_group = group_names.get(str(group_id)) if group_id is not None else None
                if row_group:
                    item["group"] = row_group
            ingredients.append(item)
            if len(ingredients) >= 200:
                break

    steps: list[dict[str, Any]] = []
    for raw_step in ss.get("steps") or []:
        if not isinstance(raw_step, dict):
            continue
        s_title = plain(raw_step.get("title") or "").strip()
        s_desc = plain(raw_step.get("description") or "").strip()
        if s_title and s_desc and s_title != s_desc and not s_desc.startswith(s_title):
            text = clip(f"{s_title}: {s_desc}", 2000)
        else:
            text = clip(s_desc or s_title, 2000)
        if not text:
            continue
        step_doc: dict[str, Any] = {"text": text}
        mode = raw_step.get("mode")
        if isinstance(mode, dict):
            mode_type = clip(str(mode.get("type") or "").strip(), 40)
            if mode_type:
                step_doc["mode"] = mode_type
            ds_list = mode.get("deviceSettings") or []
            ds = ds_list[0] if isinstance(ds_list, list) and ds_list and isinstance(ds_list[0], dict) else None
            if ds is not None:
                if ds.get("time") is not None:
                    step_doc["durationSec"] = _clamp_int(ds.get("time"), 0, 86400, 0)
                if ds.get("temperature") is not None:
                    step_doc["tempC"] = _clamp_int(ds.get("temperature"), 0, 250, 0)
                if ds.get("speed") is not None:
                    step_doc["speed"] = _clamp_int(ds.get("speed"), 0, 10, 0)
                if "clockwise" in ds and ds["clockwise"] is not None:
                    step_doc["reverse"] = not bool(ds["clockwise"])
        steps.append(step_doc)
        if len(steps) >= 150:
            break

    tags: list[str] = []
    seen_tags: set[str] = set()
    for raw_tag in rec.get("tags") or []:
        clean_tag = clip(str(raw_tag or "").strip(), 50)
        if clean_tag and clean_tag.casefold() not in seen_tags:
            seen_tags.add(clean_tag.casefold())
            tags.append(clean_tag)
            if len(tags) >= 30:
                break
    if len(tags) < 30:
        for cat in rec.get("categories") or []:
            if isinstance(cat, dict):
                cat_name = clip(plain(cat.get("name") or "").strip(), 50)
                if cat_name and cat_name.casefold() not in seen_tags:
                    seen_tags.add(cat_name.casefold())
                    tags.append(cat_name)
                    if len(tags) >= 30:
                        break

    raw_remote = rec.get("remote")
    remote: dict[str, Any] = raw_remote if isinstance(raw_remote, dict) else {}
    raw_source = str(rec.get("firebaseSource") or "").strip()
    if raw_source in _VALID_RECIPE_SOURCES:
        source = raw_source
    elif remote.get("provider") == "lidl":
        source = "lidl"
    else:
        source = "own"

    remote_refs: dict[str, int] = {}
    if isinstance(rid, int) and not isinstance(rid, bool):
        remote_refs["haRecipeId"] = rid
    if remote.get("provider") == "lidl" and isinstance(remote.get("recipe_id"), int):
        remote_refs["lidlRecipeId"] = remote["recipe_id"]

    vis = str(rec.get("firebaseVisibility") or "household")
    if vis not in _VALID_VISIBILITIES:
        vis = "household"

    updated_ms = _parse_timestamp_ms(
        rec.get("updatedAtMs") or rec.get("lastUpdated"),
        default=fallback_updated_ms,
    )

    doc: dict[str, Any] = {
        "id": doc_id,
        "title": title,
        "servings": servings,
        "prepMinutes": prep_min,
        "totalMinutes": total_min,
        "difficulty": difficulty,
        "ingredients": ingredients,
        "steps": steps,
        "tags": tags,
        "source": source,
        "visibility": vis,
        "deleted": False,
        "version": _clamp_int(rec.get("version"), 1, 1_000_000, 1),
        "updatedAtMs": updated_ms,
    }
    summary = clip(plain(rec.get("description") or "").strip(), 1000)
    if summary:
        doc["summary"] = summary
    category = clip(str(rec.get("firebaseCategory") or "").strip(), 100)
    if category:
        doc["category"] = category
    cover_path = clip(str(rec.get("firebaseCoverPath") or "").strip(), 300)
    if cover_path:
        doc["coverPath"] = cover_path
    if remote_refs:
        doc["remoteRefs"] = remote_refs
    if "firebaseCollections" in rec:
        doc["collections"] = [clip(str(name), 60) for name in rec["firebaseCollections"]][:20]
    image = recipe_image(rec)
    if image:
        doc["imageUrl"] = image
    return doc


def recipe_from_doc(doc: dict[str, Any], *, language: str = "de-DE") -> Recipe:
    """The recipe in a Firebase RecipeDoc."""
    english = language.startswith("en")
    title = str(doc.get("title") or "Recipe").strip() or "Recipe"
    summary = str(doc.get("summary") or "").strip()
    servings = _clamp_int(doc.get("servings"), 1, 100, 4)
    prep_min = _clamp_int(doc.get("prepMinutes"), 0, 1440, 0)
    total_min = _clamp_int(doc.get("totalMinutes"), 1, 2880, max(1, prep_min or 30))
    difficulty = str(doc.get("difficulty") or "medium")
    comp_map = _COMPLEXITY_BY_DIFFICULTY_EN if english else _COMPLEXITY_BY_DIFFICULTY_DE
    complexity_id = comp_map.get(difficulty, comp_map["medium"])

    default_group = "Ingredients" if english else "Zutaten"
    grouped: dict[str, list[Ingredient]] = {}
    for ing in doc.get("ingredients") or []:
        if not isinstance(ing, dict):
            continue
        name = str(ing.get("name") or "").strip()
        if not name:
            continue
        gname = str(ing.get("group") or default_group).strip() or default_group
        grouped.setdefault(gname, []).append(
            Ingredient(
                name=name,
                amount=str(ing.get("amount") or "").strip(),
                unit=str(ing.get("unit") or "").strip(),
            )
        )
    groups = [IngredientGroup(name=gname, ingredients=items) for gname, items in grouped.items()]

    steps: list[Step] = []
    for raw_step in doc.get("steps") or []:
        if not isinstance(raw_step, dict):
            continue
        text = str(raw_step.get("text") or "").strip()
        if not text:
            continue
        setting: MachineSetting | None = None
        has_setting = any(
            raw_step.get(k) is not None
            for k in ("mode", "durationSec", "tempC", "speed", "reverse")
        )
        if has_setting:
            setting = MachineSetting(
                mode=str(raw_step.get("mode") or "customized"),
                time_s=_clamp_int(raw_step.get("durationSec"), 0, 86400, 0),
                speed=_clamp_int(raw_step.get("speed"), 0, 10, 0),
                temperature=_clamp_int(raw_step.get("tempC"), 0, 250, 0),
                clockwise=not bool(raw_step.get("reverse", False)),
            )
        steps.append(Step(title=text[:80], description=text, setting=setting))

    return Recipe(
        title=title,
        description=summary,
        servings=servings,
        serving_unit="servings" if english else "Portionen",
        preparation_min=prep_min,
        ready_in_min=total_min,
        complexity_id=complexity_id,
        groups=groups,
        steps=steps,
        language=language,
    )


def firebase_recipe_to_ha(
    doc: dict[str, Any],
    *,
    local_id: int,
    existing: dict[str, Any] | None = None,
    language: str = "de-DE",
) -> dict[str, Any]:
    """Convert a Firebase RecipeDoc into a full MC-compatible KitchenStore recipe dict."""
    title = str(doc.get("title") or f"Recipe {local_id}").strip() or f"Recipe {local_id}"
    recipe = recipe_from_doc(
        {**doc, "title": title}, language=(existing or {}).get("languageLocale") or language,
    )
    payload = build_payload(recipe, status=STATUS_PRIVATE, existing=existing)

    updated_ms = _parse_timestamp_ms(doc.get("updatedAtMs"), default=_now_ms())
    payload["id"] = local_id
    payload["translationId"] = local_id
    payload["name"] = title
    payload["title"] = title
    payload["lastUpdated"] = _ms_to_iso(updated_ms)
    payload["updatedAtMs"] = updated_ms
    payload["firebaseId"] = str(doc.get("id") or local_id)
    payload["version"] = _clamp_int(doc.get("version"), 1, 1_000_000, 1)
    payload["tags"] = [str(t)[:50] for t in (doc.get("tags") or []) if str(t).strip()][:30]
    if doc.get("category"):
        payload["firebaseCategory"] = str(doc["category"])[:100]
    if doc.get("coverPath"):
        payload["firebaseCoverPath"] = str(doc["coverPath"])[:300]
    if isinstance(doc.get("collections"), list):
        payload["firebaseCollections"] = [str(name)[:60] for name in doc["collections"]][:20]
    if str(doc.get("imageUrl") or "").startswith("https://"):
        payload["firebaseImageUrl"] = str(doc["imageUrl"])[:1000]
    if doc.get("source") in _VALID_RECIPE_SOURCES:
        payload["firebaseSource"] = doc["source"]
    if doc.get("visibility") in _VALID_VISIBILITIES:
        payload["firebaseVisibility"] = doc["visibility"]

    # Preserve local HA assets & external provider tags (e.g., local cover or Lidl ref).
    if existing:
        for keep in ("detailsImage", "thumbnail", "remote", "nutrients", "lidlExportedMs", "lidlCatalogue"):
            if keep in existing and keep not in payload:
                payload[keep] = existing[keep]
    return payload


def _restamp(rec: dict[str, Any], updated_ms: int) -> None:
    """Give a recipe another time without making its copy in the Lidl account look outdated."""
    exported = rec.get("lidlExportedMs")
    if exported and int(exported) >= _parse_timestamp_ms(rec.get("updatedAtMs"), default=0):
        rec["lidlExportedMs"] = updated_ms
    rec["updatedAtMs"] = updated_ms


def _entries(data: dict[str, Any]) -> dict[tuple[str, str], dict[str, Any]]:
    """Every entry that carries a change time, by collection and local key."""
    found = {
        (kind, str(key)): row
        for kind in ("recipes", "lists", "shopping", "notes")
        for key, row in data[kind].items() if isinstance(row, dict)
    }
    found.update({("planner", str(row.get("id"))): row for row in data["planner"] if isinstance(row, dict)})
    return found


def _change_times(data: dict[str, Any]) -> dict[tuple[str, str], int]:
    times = {key: _parse_timestamp_ms(row.get("updatedAtMs"), default=0) for key, row in _entries(data).items()}
    for kind, rows in data["tombstones"].items():
        times.update({(f"deleted {kind}", fb_id): _parse_timestamp_ms(ms, default=0) for fb_id, ms in rows.items()})
    return times


def _send_next_time(data: dict[str, Any], changed: dict[tuple[str, str], int], server_time_ms: int) -> None:
    """What was changed while the sync ran must count as newer than the sync, or it is never sent (H028)."""
    now = _change_times(data)
    entries = _entries(data)
    for key, changed_ms in changed.items():
        if now.get(key) != changed_ms or changed_ms > server_time_ms:
            continue  # replaced by a newer change from the app, or new enough already
        if key in entries:
            _restamp(entries[key], server_time_ms + 1)
        else:
            data["tombstones"][key[0].removeprefix("deleted ")][key[1]] = server_time_ms + 1


def _chunks(items: list[Any], size: int) -> list[list[Any]]:
    if not items:
        return []
    return [items[i : i + size] for i in range(0, len(items), size)]


class FirebaseSyncAdapter:
    """Bidirectional delta sync adapter for IHateCooking's ``haSyncDelta`` Cloud Function.

    Offers ``name`` and ``pull`` like ``LidlSyncAdapter`` and additionally provides
    ``sync(store, ...)`` for full bidirectional push + pull delta synchronization across:
    ``recipes``, ``lists``, ``planner``, ``shopping``, ``notes``, and ``history``.
    """

    name = "firebase"

    def __init__(
        self,
        session: aiohttp.ClientSession,
        endpoint_url: str,
        bearer_token: str,
        *,
        language: str = "de-DE",
        timeout: aiohttp.ClientTimeout = _DEFAULT_TIMEOUT,
    ) -> None:
        url = (endpoint_url or "").strip()
        token = (bearer_token or "").strip()
        if not validate_sync_url(url):
            raise ValueError("Invalid Firebase sync endpoint URL (must use https://)")
        if not validate_connector_token(token):
            raise ValueError("Invalid Firebase connector token (expected householdId.connectorId.secret)")
        self._session = session
        self._endpoint_url = url
        self._token = token
        self._language = language
        self._timeout = timeout

    @property
    def endpoint_url(self) -> str:
        return self._endpoint_url

    async def _post_delta(self, body: dict[str, Any]) -> dict[str, Any]:
        headers = {
            "Authorization": f"Bearer {self._token}",
            "Content-Type": "application/json",
        }
        try:
            async with self._session.post(
                self._endpoint_url,
                json=body,
                headers=headers,
                timeout=self._timeout,
            ) as resp:
                status = resp.status
                try:
                    data = await resp.json(content_type=None)
                except (ValueError, aiohttp.ContentTypeError) as err:
                    raise FirebaseSyncError(f"haSyncDelta returned invalid JSON (HTTP {status})") from err
        except FirebaseSyncError:
            raise
        except (aiohttp.ClientError, TimeoutError) as err:
            raise FirebaseSyncError(f"haSyncDelta request failed: {err}") from err

        if status in (401, 403):
            raise FirebaseAuthError(f"haSyncDelta rejected connector token (HTTP {status})")
        if status != 200:
            err_code = data.get("error") if isinstance(data, dict) else "unknown_error"
            failure = FirebaseRejectedError if status == 400 else FirebaseSyncError
            raise failure(f"haSyncDelta failed (HTTP {status}: {err_code})")
        if not isinstance(data, dict):
            raise FirebaseSyncError("haSyncDelta returned unexpected response shape")
        return data

    def _recipe_fb_id(self, data: dict[str, Any], local_id: int) -> str:
        rec = data["recipes"].get(str(local_id))
        if isinstance(rec, dict) and rec.get("firebaseId"):
            return str(rec["firebaseId"])
        for fb_id, lid in data["firebase_sync"]["id_map"]["recipes"].items():
            if int(lid) == int(local_id):
                return str(fb_id)
        # Asked for by its number in the Lidl account.
        for rec in data["recipes"].values():
            if (rec.get("remote") or {}).get("recipe_id") == int(local_id) and rec.get("firebaseId"):
                return str(rec["firebaseId"])
        return str(local_id)

    def _list_fb_id(self, data: dict[str, Any], local_id: int) -> str:
        if int(local_id) == 0:
            return "default"
        lst = data["lists"].get(str(local_id))
        if isinstance(lst, dict) and lst.get("firebaseId"):
            return str(lst["firebaseId"])
        for fb_id, lid in data["firebase_sync"]["id_map"]["lists"].items():
            if int(lid) == int(local_id):
                return str(fb_id)
        return str(local_id)

    def _planner_fb_id(self, data: dict[str, Any], row: dict[str, Any]) -> str:
        if row.get("firebaseId"):
            return str(row["firebaseId"])
        eid = int(row["id"])
        for fb_id, lid in data["firebase_sync"]["id_map"]["planner"].items():
            if int(lid) == eid:
                return str(fb_id)
        return str(eid)

    def _resolve_local_recipe_id(
        self,
        store: KitchenStore,
        data: dict[str, Any],
        fb_id: str,
        *,
        remote_refs: dict[str, Any] | None = None,
        create_if_missing: bool = True,
    ) -> int | None:
        id_map: dict[str, int] = data["firebase_sync"]["id_map"]["recipes"]
        if fb_id in id_map:
            return int(id_map[fb_id])
        ha_ref = (remote_refs or {}).get("haRecipeId")
        # Either number can come from an earlier installation: take it only if no other recipe has it here (H028).
        for cand in (ha_ref, int(fb_id) if fb_id.isdigit() else None):
            if not isinstance(cand, int) or isinstance(cand, bool) or cand in id_map.values():
                continue
            existing = data["recipes"].get(str(cand))
            # A recipe without a shared id was sent under its number by an older version.
            if existing is None or str(existing.get("firebaseId") or cand) == fb_id:
                id_map[fb_id] = cand
                return cand
        if not create_if_missing:
            return None
        new_id = store._alloc_id(data)
        id_map[fb_id] = new_id
        return new_id

    def _resolve_local_list_id(
        self,
        store: KitchenStore,
        data: dict[str, Any],
        fb_id: str,
        *,
        is_default: bool = False,
        create_if_missing: bool = True,
    ) -> int | None:
        if is_default or fb_id in ("default", "0"):
            data["firebase_sync"]["id_map"]["lists"][fb_id] = 0
            return 0
        id_map: dict[str, int] = data["firebase_sync"]["id_map"]["lists"]
        if fb_id in id_map:
            return int(id_map[fb_id])
        if fb_id.isdigit():
            cand = int(fb_id)
            existing = data["lists"].get(str(cand))
            if cand not in id_map.values() and (
                existing is None or str(existing.get("firebaseId") or cand) == fb_id
            ):
                id_map[fb_id] = cand
                return cand
        if not create_if_missing:
            return None
        new_id = store._alloc_id(data)
        id_map[fb_id] = new_id
        return new_id

    def _resolve_local_planner_id(
        self,
        store: KitchenStore,
        data: dict[str, Any],
        fb_id: str,
        *,
        create_if_missing: bool = True,
    ) -> int | None:
        id_map: dict[str, int] = data["firebase_sync"]["id_map"]["planner"]
        if fb_id in id_map:
            return int(id_map[fb_id])
        if fb_id.isdigit():
            cand = int(fb_id)
            existing = next((r for r in data["planner"] if int(r.get("id", -1)) == cand), None)
            if cand not in id_map.values() and (
                existing is None or str(existing.get("firebaseId") or cand) == fb_id
            ):
                id_map[fb_id] = cand
                return cand
        if not create_if_missing:
            return None
        new_id = store._alloc_id(data)
        id_map[fb_id] = new_id
        return new_id

    def _collect_push(
        self,
        data: dict[str, Any],
        since_ms: int,
        now_ms: int,
    ) -> tuple[dict[str, list[dict[str, Any]]], dict[str, set[str]]]:
        """Build delta push payload for all 6 collections since ``since_ms``."""
        recipes_out: list[dict[str, Any]] = []
        lists_out: list[dict[str, Any]] = []
        planner_out: list[dict[str, Any]] = []
        shopping_out: list[dict[str, Any]] = []
        notes_out: list[dict[str, Any]] = []
        history_out: list[dict[str, Any]] = []

        pushed_ids: dict[str, set[str]] = {
            "recipes": set(),
            "lists": set(),
            "planner": set(),
            "shopping": set(),
            "notes": set(),
            "history": set(),
        }

        # 1. Recipes + recipe tombstones
        for rec in data["recipes"].values():
            if not isinstance(rec, dict) or rec.get("id") is None:
                continue
            updated_ms = _parse_timestamp_ms(rec.get("updatedAtMs") or rec.get("lastUpdated"), default=now_ms)
            if since_ms == 0 or updated_ms > since_ms:
                fb_id = self._recipe_fb_id(data, int(rec["id"]))
                doc = ha_recipe_to_firebase(rec, firebase_id=fb_id, fallback_updated_ms=updated_ms)
                # The account's list only gives titles; an empty recipe helps nobody.
                if doc["source"] == "lidl" and not doc["ingredients"] and not doc["steps"]:
                    continue
                recipes_out.append(doc)
                pushed_ids["recipes"].add(fb_id)

        for fb_id, deleted_ms in list(data["tombstones"]["recipes"].items()):
            ts = _parse_timestamp_ms(deleted_ms, default=now_ms)
            if fb_id not in pushed_ids["recipes"] and (since_ms == 0 or ts > since_ms):
                recipes_out.append({
                    "id": clip(str(fb_id), 120),
                    "title": "Deleted",
                    "deleted": True,
                    "updatedAtMs": ts,
                })
                pushed_ids["recipes"].add(str(fb_id))

        # 2. Lists + list tombstones
        for lst in data["lists"].values():
            if not isinstance(lst, dict) or lst.get("id") is None:
                continue
            lid = int(lst["id"])
            updated_ms = _parse_timestamp_ms(lst.get("updatedAtMs"), default=0)
            is_default = lid == 0
            # Skip untouched empty default list on subsequent syncs; push on initial sync or when changed.
            if (since_ms == 0 and (not is_default or lst.get("items"))) or updated_ms > since_ms:
                fb_id = self._list_fb_id(data, lid)
                name = clip(str(lst.get("name") or ("Favoriten" if is_default else f"List {lid}")).strip(), 100)
                if is_default and name == "default":
                    name = "Favourites" if self._language.startswith("en") else "Favoriten"
                recipe_ids = [self._recipe_fb_id(data, int(tid)) for tid in (lst.get("items") or [])][:1000]
                lists_out.append({
                    "id": clip(fb_id, 120),
                    "name": name or "Favoriten",
                    "isDefault": is_default,
                    "recipeIds": recipe_ids,
                    "deleted": False,
                    "updatedAtMs": updated_ms or now_ms,
                })
                pushed_ids["lists"].add(fb_id)

        for fb_id, deleted_ms in list(data["tombstones"]["lists"].items()):
            ts = _parse_timestamp_ms(deleted_ms, default=now_ms)
            if fb_id != "default" and fb_id not in pushed_ids["lists"] and (since_ms == 0 or ts > since_ms):
                lists_out.append({
                    "id": clip(str(fb_id), 120),
                    "name": "Deleted",
                    "isDefault": False,
                    "recipeIds": [],
                    "deleted": True,
                    "updatedAtMs": ts,
                })
                pushed_ids["lists"].add(str(fb_id))

        # 3. Planner + planner tombstones
        for row in data["planner"]:
            if not isinstance(row, dict) or row.get("id") is None:
                continue
            day = str(row.get("plannedTime") or "")[:10]
            if not _DAY_RE.fullmatch(day):
                continue
            updated_ms = _parse_timestamp_ms(row.get("updatedAtMs"), default=now_ms)
            if since_ms == 0 or updated_ms > since_ms:
                fb_id = self._planner_fb_id(data, row)
                rid = int(row.get("recipeId") or 0)
                fb_rid = self._recipe_fb_id(data, rid) if rid else str(row.get("firebaseRecipeId") or "unknown")
                rec = data["recipes"].get(str(rid))
                title = plain((rec or {}).get("title") or (rec or {}).get("name") or row.get("recipeTitle") or "").strip()
                entry_doc: dict[str, Any] = {
                    "id": clip(fb_id, 120),
                    "day": day,
                    "recipeId": clip(fb_rid, 120),
                    "recipeTitle": clip(title, 200),
                    "deleted": False,
                    "updatedAtMs": updated_ms,
                }
                if row.get("mealType") in _VALID_MEAL_TYPES:
                    entry_doc["mealType"] = row["mealType"]
                if isinstance(row.get("servings"), int) and 1 <= row["servings"] <= 100:
                    entry_doc["servings"] = row["servings"]
                planner_out.append(entry_doc)
                pushed_ids["planner"].add(fb_id)

        for fb_id, deleted_ms in list(data["tombstones"]["planner"].items()):
            ts = _parse_timestamp_ms(deleted_ms, default=now_ms)
            if fb_id not in pushed_ids["planner"] and (since_ms == 0 or ts > since_ms):
                planner_out.append({
                    "id": clip(str(fb_id), 120),
                    "day": "1970-01-01",
                    "recipeId": "deleted",
                    "recipeTitle": "",
                    "deleted": True,
                    "updatedAtMs": ts,
                })
                pushed_ids["planner"].add(str(fb_id))

        # 4. Shopping items (generic household items only — no Bring!/Lidl credentials or refs)
        for item in data["shopping"].values():
            if not isinstance(item, dict) or not item.get("id"):
                continue
            name = clip(str(item.get("name") or "").strip(), 200)
            if not name:
                continue
            updated_ms = _parse_timestamp_ms(item.get("updatedAtMs"), default=now_ms)
            if since_ms == 0 or updated_ms > since_ms:
                sid = clip(str(item["id"]).strip(), 120)
                src = str(item.get("source") or "ha")
                if src not in _VALID_SHOPPING_SOURCES:
                    src = "ha"
                shop_doc: dict[str, Any] = {
                    "id": sid,
                    "name": name,
                    "amount": clip(str(item.get("amount") or "").strip(), 40),
                    "unit": clip(str(item.get("unit") or "").strip(), 40),
                    "checked": bool(item.get("checked")),
                    "source": src,
                    "deleted": bool(item.get("deleted")),
                    "updatedAtMs": updated_ms,
                }
                if item.get("category"):
                    shop_doc["category"] = clip(str(item["category"]).strip(), 80)
                if item.get("recipeId"):
                    shop_doc["recipeId"] = clip(str(item["recipeId"]).strip(), 120)
                shopping_out.append(shop_doc)
                pushed_ids["shopping"].add(sid)

        # 5. Personal notes & ratings
        for raw_rid, note in data["notes"].items():
            if not isinstance(note, dict):
                continue
            updated_ms = _parse_timestamp_ms(
                note.get("updatedAtMs") or note.get("last_cooked"),
                default=now_ms,
            )
            if since_ms == 0 or updated_ms > since_ms:
                fb_rid = self._recipe_fb_id(data, int(raw_rid)) if str(raw_rid).isdigit() else str(raw_rid)
                note_doc: dict[str, Any] = {
                    "recipeId": clip(fb_rid, 120),
                    "note": clip(str(note.get("note") or ""), 2000),
                    "rating": _clamp_int(note.get("rating"), 0, 5, 0),
                    "cookCount": _clamp_int(note.get("cook_count"), 0, 1_000_000, 0),
                    "updatedAtMs": updated_ms,
                }
                last_cooked_ms = _parse_timestamp_ms(note.get("last_cooked"), default=0)
                if last_cooked_ms > 0:
                    note_doc["lastCookedMs"] = last_cooked_ms
                notes_out.append(note_doc)
                pushed_ids["notes"].add(fb_rid)

        # 6. Cooking history
        for row in data["history"]:
            if not isinstance(row, dict):
                continue
            cooked_ms = _parse_timestamp_ms(row.get("cooked_at"), default=0)
            if cooked_ms <= 0:
                continue
            if since_ms == 0 or cooked_ms > since_ms:
                hid = _history_id(row, cooked_ms)
                raw_rid = row.get("recipe_id")
                fb_rid = (
                    self._recipe_fb_id(data, int(raw_rid))
                    if isinstance(raw_rid, int) or (isinstance(raw_rid, str) and raw_rid.isdigit())
                    else str(raw_rid or "unknown")
                )
                history_out.append({
                    "id": hid,
                    "recipeId": clip(fb_rid, 120),
                    "title": clip(str(row.get("title") or ""), 200),
                    "cookedAtMs": cooked_ms,
                    "source": clip(str(row.get("source") or "ha"), 40),
                })
                pushed_ids["history"].add(hid)

        return (
            {
                "recipes": recipes_out,
                "lists": lists_out,
                "planner": planner_out,
                "shopping": shopping_out,
                "notes": notes_out,
                "history": history_out,
            },
            pushed_ids,
        )

    async def _remaining_pages(self, since_ms: int, pull: dict[str, Any]) -> list[dict[str, Any]]:
        """Fetch the pages after the first one. Raises when the server's answers don't lead to an end."""
        pages: list[dict[str, Any]] = []
        seen: set[str] = set()
        while pull.get("hasMore") is True:
            cursor = pull.get("cursor")
            if not isinstance(cursor, str) or not cursor or cursor in seen or len(seen) >= MAX_PULL_PAGES:
                raise FirebaseSyncError("haSyncDelta announced more data without a usable cursor")
            seen.add(cursor)
            resp = await self._post_delta({"sinceMs": since_ms, "cursor": cursor})
            page = resp.get("pull")
            if not isinstance(page, dict):
                raise FirebaseSyncError("haSyncDelta returned a page without data")
            pages.append(page)
            pull = page
        return pages

    def _apply_pull(
        self,
        store: KitchenStore,
        data: dict[str, Any],
        pulled: dict[str, list[dict[str, Any]]],
        *,
        cloud_wins: bool,
        echoes: dict[str, dict[str, set[int]]],
        server_time_ms: int,
        since_ms: int = 0,
        changed: dict[tuple[str, str], int] | None = None,
        catch_up: bool = False,
    ) -> dict[str, int]:
        """Apply pulled Firebase documents into KitchenStore according to conflict policy.

        ``catch_up`` marks the one full pull after an update (H027): it adds what is missing and leaves
        entries of the same age alone. Only lists of the same age are taken over, because an earlier
        sync dropped their recipes that had not arrived.

        ``echoes`` holds the times under which the server stores what this sync sent. An entry with another
        time is somebody else's change, also when this sync sent the same entry (H028). ``changed`` names what
        was changed here while the sync ran. Entries up to ``since_ms`` are repeated on purpose.
        """
        changed = changed or {}
        tombstones = data["tombstones"]
        counts = {
            "recipes": 0,
            "lists": 0,
            "planner": 0,
            "shopping": 0,
            "notes": 0,
            "history": 0,
        }

        def _is_echo(kind: str, fb_id: str, remote_updated: int) -> bool:
            return remote_updated in echoes.get(kind, {}).get(fb_id, ())

        def _deleted_here(kind: str, fb_id: str, remote_updated: int) -> bool:
            return _parse_timestamp_ms(tombstones[kind].get(fb_id), default=-1) >= remote_updated

        def _should_apply(local_updated: int, remote_updated: int) -> bool:
            if cloud_wins and not catch_up and remote_updated > since_ms:
                return remote_updated >= local_updated
            return remote_updated > local_updated

        # 1. Recipes
        for doc in pulled.get("recipes") or []:
            if not isinstance(doc, dict) or not doc.get("id"):
                continue
            fb_id = str(doc["id"])
            remote_ms = _parse_timestamp_ms(doc.get("updatedAtMs"), default=server_time_ms)
            # What this sync sent itself only gets the server's time.
            if _is_echo("recipes", fb_id, remote_ms):
                lid = self._resolve_local_recipe_id(store, data, fb_id, remote_refs=doc.get("remoteRefs"), create_if_missing=False)
                if lid is not None and str(lid) in data["recipes"]:
                    data["recipes"][str(lid)]["firebaseId"] = fb_id
                    if ("recipes", str(lid)) not in changed:
                        _restamp(data["recipes"][str(lid)], remote_ms)
                continue

            if doc.get("deleted"):
                lid = self._resolve_local_recipe_id(store, data, fb_id, remote_refs=doc.get("remoteRefs"), create_if_missing=False)
                if lid is None:
                    continue
                existing = data["recipes"].get(str(lid))
                if existing is None:
                    continue
                local_ms = _parse_timestamp_ms(existing.get("updatedAtMs") or existing.get("lastUpdated"), default=0)
                if _should_apply(local_ms, remote_ms):
                    dropped = data["recipes"].pop(str(lid), None) or {}
                    linked = (dropped.get("remote") or {}).get("recipe_id")
                    if linked is not None:  # so the automatic Lidl sync does not bring it back
                        data["lidl_removed"] = [*(data.get("lidl_removed") or []), linked][-500:]
                    for lst in data["lists"].values():
                        lst["items"] = [i for i in lst.get("items", []) if i != lid]
                    data["planner"] = [p for p in data["planner"] if p.get("recipeId") != lid]
                    counts["recipes"] += 1
                continue

            if _deleted_here("recipes", fb_id, remote_ms):
                continue
            lid = self._resolve_local_recipe_id(store, data, fb_id, remote_refs=doc.get("remoteRefs"), create_if_missing=True)
            assert lid is not None
            existing = data["recipes"].get(str(lid))
            if existing is not None:
                local_ms = _parse_timestamp_ms(existing.get("updatedAtMs") or existing.get("lastUpdated"), default=0)
                if not _should_apply(local_ms, remote_ms):
                    continue
            data["recipes"][str(lid)] = firebase_recipe_to_ha(
                doc, local_id=lid, existing=existing, language=self._language,
            )
            counts["recipes"] += 1

        # 2. Lists
        for doc in pulled.get("lists") or []:
            if not isinstance(doc, dict) or not doc.get("id"):
                continue
            fb_id = str(doc["id"])
            remote_ms = _parse_timestamp_ms(doc.get("updatedAtMs"), default=server_time_ms)
            is_default = bool(doc.get("isDefault")) or fb_id in ("default", "0")
            if _is_echo("lists", fb_id, remote_ms):
                lid = self._resolve_local_list_id(store, data, fb_id, is_default=is_default, create_if_missing=False)
                if lid is not None and str(lid) in data["lists"]:
                    data["lists"][str(lid)]["firebaseId"] = fb_id
                    if ("lists", str(lid)) not in changed:
                        data["lists"][str(lid)]["updatedAtMs"] = remote_ms
                continue

            if doc.get("deleted") and not is_default:
                lid = self._resolve_local_list_id(store, data, fb_id, is_default=False, create_if_missing=False)
                if lid is not None and str(lid) in data["lists"]:
                    local_ms = _parse_timestamp_ms(data["lists"][str(lid)].get("updatedAtMs"), default=0)
                    if _should_apply(local_ms, remote_ms):
                        data["lists"].pop(str(lid), None)
                        counts["lists"] += 1
                continue

            if _deleted_here("lists", fb_id, remote_ms):
                continue
            lid = self._resolve_local_list_id(store, data, fb_id, is_default=is_default, create_if_missing=True)
            assert lid is not None
            existing = data["lists"].get(str(lid))
            if existing is not None:
                local_ms = _parse_timestamp_ms(existing.get("updatedAtMs"), default=0)
                if not _should_apply(local_ms, remote_ms) and not (catch_up and remote_ms == local_ms):
                    continue
            mapped_items: list[int] = []
            for raw_rid in doc.get("recipeIds") or []:
                local_rid = self._resolve_local_recipe_id(store, data, str(raw_rid), create_if_missing=False)
                if local_rid is not None and local_rid not in mapped_items:
                    mapped_items.append(local_rid)
            data["lists"][str(lid)] = {
                "id": lid,
                "name": "default" if lid == 0 else str(doc.get("name") or f"List {lid}")[:50],
                "seqNo": 0 if lid == 0 else (existing.get("seqNo", len(data["lists"])) if existing else len(data["lists"])),
                "items": mapped_items,
                "updatedAtMs": remote_ms,
                "firebaseId": fb_id,
            }
            counts["lists"] += 1

        # 3. Planner
        planner_by_id: dict[int, dict[str, Any]] = {
            int(row["id"]): row for row in data["planner"] if isinstance(row, dict) and row.get("id") is not None
        }
        for doc in pulled.get("planner") or []:
            if not isinstance(doc, dict) or not doc.get("id"):
                continue
            fb_id = str(doc["id"])
            remote_ms = _parse_timestamp_ms(doc.get("updatedAtMs"), default=server_time_ms)
            if _is_echo("planner", fb_id, remote_ms):
                eid = self._resolve_local_planner_id(store, data, fb_id, create_if_missing=False)
                if eid is not None and eid in planner_by_id:
                    planner_by_id[eid]["firebaseId"] = fb_id
                    if ("planner", str(eid)) not in changed:
                        planner_by_id[eid]["updatedAtMs"] = remote_ms
                continue

            # An entry without a recipe is free text from the app. It has no place here (H031).
            if doc.get("deleted") or not str(doc.get("recipeId") or "").strip():
                eid = self._resolve_local_planner_id(store, data, fb_id, create_if_missing=False)
                if eid is not None and eid in planner_by_id:
                    local_ms = _parse_timestamp_ms(planner_by_id[eid].get("updatedAtMs"), default=0)
                    if _should_apply(local_ms, remote_ms):
                        planner_by_id.pop(eid, None)
                        counts["planner"] += 1
                continue

            day = str(doc.get("day") or "")[:10]
            if not _DAY_RE.fullmatch(day):
                continue
            if _deleted_here("planner", fb_id, remote_ms):
                continue
            planned = data["firebase_sync"]["id_map"]["recipes"].get(str(doc["recipeId"]))
            if remote_ms <= since_ms and planned is not None and str(planned) not in data["recipes"]:
                continue  # taken off the planner when its recipe was deleted
            eid = self._resolve_local_planner_id(store, data, fb_id, create_if_missing=True)
            assert eid is not None
            existing = planner_by_id.get(eid)
            if existing is not None:
                local_ms = _parse_timestamp_ms(existing.get("updatedAtMs"), default=0)
                if not _should_apply(local_ms, remote_ms):
                    continue
            local_rid = self._resolve_local_recipe_id(
                store, data, str(doc["recipeId"]), create_if_missing=True,
            )
            assert local_rid is not None
            row: dict[str, Any] = {
                "id": eid,
                "recipeId": local_rid,
                "plannedTime": f"{day} 00:00:00",
                "updatedAtMs": remote_ms,
                "firebaseId": fb_id,
            }
            if doc.get("recipeTitle"):
                row["recipeTitle"] = str(doc["recipeTitle"])[:200]
            if doc.get("mealType") in _VALID_MEAL_TYPES:
                row["mealType"] = doc["mealType"]
            if isinstance(doc.get("servings"), int) and 1 <= doc["servings"] <= 100:
                row["servings"] = doc["servings"]
            planner_by_id[eid] = row
            counts["planner"] += 1
        data["planner"] = list(planner_by_id.values())

        # 4. Shopping
        for doc in pulled.get("shopping") or []:
            if not isinstance(doc, dict) or not doc.get("id"):
                continue
            sid = str(doc["id"])[:120]
            remote_ms = _parse_timestamp_ms(doc.get("updatedAtMs"), default=server_time_ms)
            if _is_echo("shopping", sid, remote_ms):
                if sid in data["shopping"] and ("shopping", sid) not in changed:
                    data["shopping"][sid]["updatedAtMs"] = remote_ms
                continue

            existing = data["shopping"].get(sid)
            if isinstance(existing, dict):
                local_ms = _parse_timestamp_ms(existing.get("updatedAtMs"), default=0)
                if not _should_apply(local_ms, remote_ms):
                    continue
            name = str(doc.get("name") or (existing or {}).get("name") or "").strip()[:200]
            if not name and not doc.get("deleted"):
                continue
            src = str(doc.get("source") or "app")
            if src not in _VALID_SHOPPING_SOURCES:
                src = "app"
            shop_entry: dict[str, Any] = {
                "id": sid,
                "name": name or "Deleted",
                "amount": str(doc.get("amount") or "").strip()[:40],
                "unit": str(doc.get("unit") or "").strip()[:40],
                "checked": bool(doc.get("checked")),
                "source": src,
                "deleted": bool(doc.get("deleted")),
                "updatedAtMs": remote_ms,
            }
            if doc.get("category"):
                shop_entry["category"] = str(doc["category"]).strip()[:80]
            if doc.get("recipeId"):
                shop_entry["recipeId"] = str(doc["recipeId"]).strip()[:120]
            data["shopping"][sid] = shop_entry
            counts["shopping"] += 1

        # 5. Notes
        for doc in pulled.get("notes") or []:
            if not isinstance(doc, dict) or not doc.get("recipeId"):
                continue
            fb_rid = str(doc["recipeId"])
            remote_ms = _parse_timestamp_ms(doc.get("updatedAtMs"), default=server_time_ms)
            local_rid = self._resolve_local_recipe_id(store, data, fb_rid, create_if_missing=False)
            note_key = str(local_rid) if local_rid is not None else fb_rid
            existing = data["notes"].get(note_key)
            if _is_echo("notes", fb_rid, remote_ms):
                if isinstance(existing, dict) and ("notes", note_key) not in changed:
                    existing["updatedAtMs"] = remote_ms
                continue
            if isinstance(existing, dict):
                local_ms = _parse_timestamp_ms(existing.get("updatedAtMs") or existing.get("last_cooked"), default=0)
                if not _should_apply(local_ms, remote_ms):
                    continue
            rating_val = _clamp_int(doc.get("rating"), 0, 5, 0)
            last_cooked_ms = _parse_timestamp_ms(doc.get("lastCookedMs"), default=0)
            data["notes"][note_key] = {
                "note": str(doc.get("note") or "")[:2000],
                "rating": None if rating_val == 0 else rating_val,
                "cook_count": max(
                    _clamp_int(doc.get("cookCount"), 0, 1_000_000, 0),
                    _clamp_int((existing or {}).get("cook_count"), 0, 1_000_000, 0),
                ),
                "last_cooked": _ms_to_iso(last_cooked_ms) if last_cooked_ms > 0 else (existing or {}).get("last_cooked"),
                "updatedAtMs": remote_ms,
            }
            counts["notes"] += 1

        # 6. Cooking history (append-only deduplicated)
        existing_history: list[dict[str, Any]] = list(data.get("history") or [])
        seen_ids: set[str] = set()
        for row in existing_history:
            if isinstance(row, dict):
                cooked_ms = _parse_timestamp_ms(row.get("cooked_at"), default=0)
                seen_ids.add(_history_id(row, cooked_ms))

        for doc in pulled.get("history") or []:
            if not isinstance(doc, dict) or not doc.get("id"):
                continue
            hid = str(doc["id"])[:120]
            if hid in seen_ids:
                continue
            cooked_ms = _parse_timestamp_ms(doc.get("cookedAtMs"), default=server_time_ms)
            fb_rid = str(doc.get("recipeId") or "")
            local_rid = self._resolve_local_recipe_id(store, data, fb_rid, create_if_missing=False)
            recipe_id_val: int | str = local_rid if local_rid is not None else fb_rid
            existing_history.append({
                "id": hid,
                "recipe_id": recipe_id_val,
                "title": str(doc.get("title") or "")[:200],
                "cooked_at": _ms_to_iso(cooked_ms),
                "source": str(doc.get("source") or "app")[:40],
            })
            seen_ids.add(hid)
            counts["history"] += 1

        if counts["history"] > 0:
            existing_history.sort(key=lambda r: _parse_timestamp_ms(r.get("cooked_at"), default=0))
            data["history"] = existing_history[-_MAX_HISTORY:]

        return counts

    async def sync(
        self,
        store: KitchenStore,
        *,
        push: bool = True,
        overwrite_local: bool | None = None,
    ) -> dict[str, Any]:
        """Run a full bidirectional delta sync against IHateCooking's ``haSyncDelta``."""
        async with store.sync_lock:
            return await self._sync(store, push=push, overwrite_local=overwrite_local)

    async def _sync(self, store: KitchenStore, *, push: bool, overwrite_local: bool | None) -> dict[str, Any]:
        sync_started_ms = _now_ms()
        async with store._lock:
            data = await store._ensure()
            since_ms = _parse_timestamp_ms(data["firebase_sync"].get("last_sync_ms"), default=0)
            # Versions before H027 read only the first page: fetch everything once to fill the gaps.
            catch_up = since_ms > 0 and data["firebase_sync"].get("all_pages_read") is not True
            look_back = sync_started_ms - int(data["firebase_sync"].get("last_look_back_ms") or 0) >= LOOK_BACK_EVERY_MS
            pull_since_ms = 0 if catch_up else max(0, since_ms - (LOOK_BACK_MS if look_back else PULL_OVERLAP_MS))
            before = _change_times(data)
            if push:
                push_collections, pushed_ids = self._collect_push(data, since_ms, sync_started_ms)
            else:
                push_collections = {
                    "recipes": [], "lists": [], "planner": [],
                    "shopping": [], "notes": [], "history": [],
                }
                pushed_ids = {k: set() for k in push_collections}

        # Split push payload into schema-compliant chunks so large households never exceed Zod limits.
        recipe_chunks = _chunks(push_collections["recipes"], MAX_PUSH_RECIPES)
        list_chunks = _chunks(push_collections["lists"], MAX_PUSH_LISTS)
        planner_chunks = _chunks(push_collections["planner"], MAX_PUSH_PLANNER)
        shopping_chunks = _chunks(push_collections["shopping"], MAX_PUSH_SHOPPING)
        note_chunks = _chunks(push_collections["notes"], MAX_PUSH_NOTES)
        history_chunks = _chunks(push_collections["history"], MAX_PUSH_HISTORY)
        num_calls = max(
            1,
            len(recipe_chunks),
            len(list_chunks),
            len(planner_chunks),
            len(shopping_chunks),
            len(note_chunks),
            len(history_chunks),
        )

        accepted_totals = {
            "recipes": 0, "lists": 0, "planner": 0,
            "shopping": 0, "notes": 0, "history": 0,
        }
        pulled_merged: dict[str, list[dict[str, Any]]] = {
            "recipes": [], "lists": [], "planner": [],
            "shopping": [], "notes": [], "history": [],
        }
        echoes: dict[str, dict[str, set[int]]] = {key: {} for key in push_collections}
        server_time_ms = sync_started_ms
        server_sync_mode = "local_primary"

        for idx in range(num_calls):
            is_last = idx == num_calls - 1
            chunk_push = {
                "recipes": recipe_chunks[idx] if idx < len(recipe_chunks) else [],
                "lists": list_chunks[idx] if idx < len(list_chunks) else [],
                "planner": planner_chunks[idx] if idx < len(planner_chunks) else [],
                "shopping": shopping_chunks[idx] if idx < len(shopping_chunks) else [],
                "notes": note_chunks[idx] if idx < len(note_chunks) else [],
                "history": history_chunks[idx] if idx < len(history_chunks) else [],
            }
            req_body: dict[str, Any] = {
                # Only pull full delta on the final call; intermediate calls skip redundant pull scans.
                "sinceMs": pull_since_ms if is_last else (sync_started_ms + 86_400_000),
            }
            if push and any(chunk_push.values()):
                req_body["push"] = chunk_push

            resp = await self._post_delta(req_body)
            server_time_ms = _parse_timestamp_ms(resp.get("serverTimeMs"), default=server_time_ms)
            # The server stores an accepted entry under its own time, or under ours if that is later.
            for kind, sent in chunk_push.items():
                for row in sent if kind != "history" else ():
                    sent_ms = int(row["updatedAtMs"])
                    echoes[kind][str(row.get("id") or row["recipeId"])] = {sent_ms, max(sent_ms, server_time_ms)}
            if resp.get("syncMode") in ("local_primary", "cloud_primary"):
                server_sync_mode = resp["syncMode"]
            accepted = resp.get("accepted") or {}
            for key in accepted_totals:
                accepted_totals[key] += int(accepted.get(key) or 0)
            if is_last:
                pull_data = resp.get("pull") or {}
                for page in [pull_data, *await self._remaining_pages(pull_since_ms, pull_data)]:
                    for key in pulled_merged:
                        rows = page.get(key)
                        if isinstance(rows, list):
                            pulled_merged[key].extend(rows)

        cloud_wins = (server_sync_mode == "cloud_primary") if overwrite_local is None else overwrite_local

        async with store._lock:
            data = await store._ensure()
            changed = {key: ms for key, ms in _change_times(data).items() if before.get(key) != ms}
            applied = self._apply_pull(
                store,
                data,
                pulled_merged,
                cloud_wins=cloud_wins,
                echoes=echoes,
                server_time_ms=server_time_ms,
                since_ms=since_ms,
                changed=changed,
                catch_up=catch_up,
            )
            # Clear tombstones that were pushed in this cycle.
            if push:
                for kind in ("recipes", "lists", "planner"):
                    tombstones = data["tombstones"][kind]
                    for fb_id in list(tombstones.keys()):
                        if fb_id in pushed_ids[kind] and _parse_timestamp_ms(tombstones[fb_id], 0) <= sync_started_ms:
                            tombstones.pop(fb_id, None)
            _send_next_time(data, changed, server_time_ms)
            data["firebase_sync"]["last_sync_ms"] = server_time_ms
            if look_back or pull_since_ms == 0:
                data["firebase_sync"]["last_look_back_ms"] = sync_started_ms
            data["firebase_sync"]["all_pages_read"] = True
            await store._save()

        return {
            "server_time_ms": server_time_ms,
            "sync_mode": server_sync_mode,
            "accepted": accepted_totals,
            "pulled": applied,
            "synced_recipes": applied["recipes"],
        }

    async def pull(self, store: KitchenStore, *, overwrite_local: bool = True) -> dict[str, int]:
        """Pull remote deltas into KitchenStore."""
        result = await self.sync(store, push=False, overwrite_local=overwrite_local)
        pulled = result["pulled"]
        return {
            "synced_recipes": int(pulled["recipes"]),
            "synced_lists": int(pulled["lists"]),
            "synced_planner": int(pulled["planner"]),
            "synced_shopping": int(pulled["shopping"]),
            "synced_notes": int(pulled["notes"]),
            "synced_history": int(pulled["history"]),
        }


async def sync_with_firebase(
    store: KitchenStore,
    session: aiohttp.ClientSession,
    endpoint_url: str,
    bearer_token: str,
    *,
    language: str = "de-DE",
    overwrite_local: bool | None = None,
) -> dict[str, Any]:
    """Convenience helper matching ``sync_from_lidl`` for running a full delta sync."""
    adapter = FirebaseSyncAdapter(session, endpoint_url, bearer_token, language=language)
    return await adapter.sync(store, push=True, overwrite_local=overwrite_local)
