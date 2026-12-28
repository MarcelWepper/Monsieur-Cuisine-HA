"""Local ingredient index for pantry/leftover matching and AI Vision photo recipe import."""
from __future__ import annotations

import asyncio
import base64
from dataclasses import asdict
import io
import json
import logging
from pathlib import Path
import tempfile
from typing import Any, cast

import aiohttp
from PIL import Image, ImageOps, UnidentifiedImageError
from homeassistant.const import ATTR_SUPPORTED_FEATURES
from homeassistant.core import Context, HomeAssistant
from homeassistant.exceptions import HomeAssistantError, ServiceValidationError
from homeassistant.helpers.storage import Store

from .const import DOMAIN
from .mcbridge.client import McApiError, McClient
from .mcbridge.pantry import extract_ingredients, match_recipes, parse_have
from .mcbridge.payload import plain
from .mcbridge.sources import from_simple
from .recipe_edit import options as editor_options

_LOGGER = logging.getLogger(__name__)
_DATA = f"{DOMAIN}_pantry_index"
_MAX_FETCH_PER_CALL = 25
_MAX_PHOTO_B64 = 14_000_000  # ~10 MB decoded
_MAX_PHOTO_EDGE = 1600

_PantryStore = Store[dict[str, dict[str, dict[str, Any]]]]


def _store(hass: HomeAssistant) -> tuple[asyncio.Lock, _PantryStore]:
    if _DATA not in hass.data:
        hass.data[_DATA] = (
            asyncio.Lock(),
            Store(hass, 1, f"{DOMAIN}.pantry_index", private=True, atomic_writes=True),
        )
    return cast(tuple[asyncio.Lock, _PantryStore], hass.data[_DATA])


def _recipe_meta(row: dict[str, Any], source: str) -> dict[str, Any]:
    return {
        "id": row.get("id"),
        "title": plain(row.get("title") or row.get("name")),
        "image": row.get("thumbnail") or row.get("detailsImage") or row.get("image"),
        "duration": row.get("duration") or row.get("readyInMin"),
        "serving": row.get("serving") or row.get("servings"),
        "unit": plain(row.get("servingUnit") or row.get("serving_unit")),
        "source": source,
        "updated": str(row.get("lastUpdated") or row.get("updatedAt") or ""),
    }


async def _fetch_recipe_detail(client: McClient, rid: int, source: str) -> dict[str, Any] | None:
    try:
        if source == "own":
            return await client.get_own_recipe(rid)
        return await client.get_recipe(rid, web=True)
    except (McApiError, aiohttp.ClientError, TimeoutError):
        return None


async def find_pantry_matches(
    hass: HomeAssistant,
    account: str,
    client: McClient,
    have_raw: str | list[str],
    *,
    max_missing: int = 10,
    limit: int = 20,
) -> dict[str, Any]:
    """Refresh missing/changed recipes in the local ingredient index and rank matches."""
    have = parse_have(have_raw)
    if not have:
        return {"matches": [], "have": [], "indexed": 0, "total": 0}

    # Gather own recipes (up to 300) and favourites (best effort).
    candidates: dict[str, dict[str, Any]] = {}
    try:
        first = await client.list_own_recipes(query="", page=1, size=30)
        own_rows = list(first.get("recipes") or [])
        total_pages = min((int(first.get("total") or 0) + 29) // 30, 10)
        for page in range(2, total_pages + 1):
            batch = await client.list_own_recipes(query="", page=page, size=30)
            own_rows.extend(batch.get("recipes") or [])
        for row in own_rows:
            if row.get("id") is not None:
                candidates[str(row["id"])] = _recipe_meta(row, "own")
    except (McApiError, aiohttp.ClientError, TimeoutError) as err:
        raise HomeAssistantError(translation_domain=DOMAIN, translation_key="recipe_list_unavailable") from err

    try:
        for row in await client.favorite_recipes():
            if row.get("id") is not None and str(row["id"]) not in candidates:
                candidates[str(row["id"])] = _recipe_meta(row, "favorite")
    except (McApiError, aiohttp.ClientError, TimeoutError, ValueError):
        pass

    lock, store = _store(hass)
    async with lock:
        all_data = await store.async_load() or {}
        cache = dict(all_data.get(account) or {})

    # Lazily fetch details for uncached or updated recipes (capped per call to stay gentle).
    dirty = False
    fetched = 0
    for key, meta in candidates.items():
        cached = cache.get(key)
        if cached and cached.get("updated") == meta["updated"] and "ingredients" in cached:
            # Keep metadata fresh without refetching ingredients.
            cached.update({k: meta[k] for k in ("title", "image", "duration", "serving", "unit", "source") if meta.get(k)})
            continue
        if fetched >= _MAX_FETCH_PER_CALL:
            continue
        rid = meta.get("id")
        if not isinstance(rid, int):
            continue
        detail = await _fetch_recipe_detail(client, rid, str(meta["source"]))
        fetched += 1
        if detail is None:
            continue
        cache[key] = {**meta, "ingredients": extract_ingredients(detail)}
        dirty = True

    # Prune deleted recipes from this account's cache.
    stale = [key for key in cache if key not in candidates]
    for key in stale:
        cache.pop(key, None)
        dirty = True

    if dirty:
        async with lock:
            all_data = await store.async_load() or {}
            all_data[account] = cache
            await store.async_save(all_data)

    indexed_rows = [row for row in cache.values() if row.get("ingredients")]
    matches = match_recipes(indexed_rows, have, max_missing=max_missing, limit=limit)
    return {
        "matches": matches,
        "have": have,
        "indexed": len(indexed_rows),
        "total": len(candidates),
    }


def _prepare_scan_jpeg(image_b64: str) -> bytes:
    """Decode and resize an uploaded recipe photo to a compact RGB JPEG."""
    if not isinstance(image_b64, str) or not image_b64 or len(image_b64) > _MAX_PHOTO_B64:
        raise ValueError("Invalid photo size")
    cleaned = image_b64.split(",", 1)[1] if image_b64.startswith("data:") and "," in image_b64 else image_b64
    try:
        raw = base64.b64decode(cleaned, validate=True)
    except ValueError as err:
        raise ValueError("Invalid base64 image") from err
    try:
        with Image.open(io.BytesIO(raw)) as opened:
            opened.load()
            img = ImageOps.exif_transpose(opened)
            if img.mode in ("RGBA", "LA") or (img.mode == "P" and "transparency" in img.info):
                rgba = img.convert("RGBA")
                bg = Image.new("RGB", rgba.size, (255, 255, 255))
                bg.paste(rgba, mask=rgba.split()[-1])
                rgb = bg
            else:
                rgb = img.convert("RGB")
            rgb.thumbnail((_MAX_PHOTO_EDGE, _MAX_PHOTO_EDGE), Image.Resampling.LANCZOS)
            buf = io.BytesIO()
            rgb.save(buf, format="JPEG", quality=85, subsampling=2)
            return buf.getvalue()
    except (UnidentifiedImageError, OSError, ValueError) as err:
        raise ValueError("Undecodable image") from err


def _parse_ai_recipe(raw: Any) -> dict[str, Any]:
    """Accept either a structured dict or a JSON string (possibly fenced in markdown)."""
    if isinstance(raw, dict):
        return raw
    if isinstance(raw, str):
        text = raw.strip()
        if text.startswith("```"):
            lines = text.splitlines()
            text = "\n".join(line for line in lines if not line.strip().startswith("```")).strip()
        try:
            parsed = json.loads(text)
            if isinstance(parsed, dict):
                return parsed
        except ValueError:
            pass
    raise ValueError("AI response did not contain a valid recipe JSON object")


def _vision_entity(hass: HomeAssistant) -> str:
    """The first AI Task entity that can read pictures, for a home without a preferred one."""
    from homeassistant.components.ai_task import AITaskEntityFeature

    usable = [(state.entity_id, features) for state in hass.states.async_all("ai_task")
              if AITaskEntityFeature.GENERATE_DATA in (
                  features := AITaskEntityFeature(state.attributes.get(ATTR_SUPPORTED_FEATURES) or 0))]
    if not usable:
        raise HomeAssistantError(translation_domain=DOMAIN, translation_key="ai_task_unavailable")
    for entity_id, features in usable:
        if AITaskEntityFeature.SUPPORT_ATTACHMENTS in features:
            return entity_id
    raise HomeAssistantError(translation_domain=DOMAIN, translation_key="ai_task_no_vision")


async def _run_vision_task(
    hass: HomeAssistant,
    context: Context,
    jpeg_bytes: bytes,
    instructions: str,
) -> Any:
    """Run an AI Task on the photo. Home Assistant picks the preferred entity and checks permissions."""
    from homeassistant.components import ai_task

    from .media_source import offer_photo

    if "ai_task" not in hass.config.components:
        raise HomeAssistantError(translation_domain=DOMAIN, translation_key="ai_task_unavailable")

    def _write_temp() -> Path:
        with tempfile.NamedTemporaryFile(mode="wb", suffix=".jpg", delete=False) as fh:
            fh.write(jpeg_bytes)
            return Path(fh.name)

    temp_path = await hass.async_add_executor_job(_write_temp)
    try:
        with offer_photo(hass, temp_path) as media_content_id:
            async def generate(entity_id: str | None) -> Any:
                result = await ai_task.async_generate_data(
                    hass,
                    task_name="monsieur_cuisine_recipe_scan",
                    entity_id=entity_id,
                    instructions=instructions,
                    attachments=[{"media_content_id": media_content_id, "media_content_type": "image/jpeg"}],
                    context=context,
                )
                return result.data

            try:
                return await generate(None)
            except ServiceValidationError as err:
                if err.translation_domain != ai_task.DOMAIN:
                    raise
                if err.translation_key == "attachments_not_supported":
                    raise HomeAssistantError(translation_domain=DOMAIN, translation_key="ai_task_no_vision") from err
                if err.translation_key not in ("no_entity", "entity_not_found"):
                    raise
            # No preferred entity, or it is gone.
            return await generate(_vision_entity(hass))
    finally:
        await hass.async_add_executor_job(lambda: temp_path.unlink(missing_ok=True))


async def extract_recipe_from_photo(
    hass: HomeAssistant,
    context: Context,
    image_b64: str,
    *,
    language: str = "de-DE",
) -> dict[str, Any]:
    """Scan a cookbook/recipe photo via HA's AI Task vision entity and return an editor-ready draft."""
    try:
        jpeg = await hass.async_add_executor_job(_prepare_scan_jpeg, image_b64)
    except ValueError as err:
        raise HomeAssistantError(translation_domain=DOMAIN, translation_key="cover_image_invalid") from err

    english = language.startswith("en")
    instructions = (
        "Read the recipe in this photo and return ONLY a single JSON object (no markdown, no prose) with keys: "
        '"title" (string), "description" (short string), "servings" (integer, default 4), '
        '"preparation_min" (integer minutes, min 5), "ready_in_min" (integer total minutes, min 10), '
        '"ingredients" (list of strings like "200 g flour", "1 tsp salt"), '
        '"steps" (list of concise cooking step strings; include Monsieur Cuisine settings like '
        '"10 min / 100 °C / speed 1" or "5 sec / speed 5" where applicable). '
        f'Write the recipe in {"English" if english else "German"}.'
    )
    try:
        raw = await _run_vision_task(hass, context, jpeg, instructions)
        data = _parse_ai_recipe(raw)
    except HomeAssistantError:
        raise
    except Exception as err:  # noqa: BLE001
        _LOGGER.warning("Photo recipe scan failed: %s", err)
        raise HomeAssistantError(translation_domain=DOMAIN, translation_key="photo_scan_failed") from err

    title = str(data.get("title") or "").strip() or ("Scanned recipe" if english else "Gescanntes Rezept")
    raw_ings: list[Any] = data["ingredients"] if isinstance(data.get("ingredients"), list) else []
    ingredients = [{"line": str(item).strip()} for item in raw_ings if str(item).strip()]
    raw_steps: list[Any] = data["steps"] if isinstance(data.get("steps"), list) else []
    steps = [str(step).strip() for step in raw_steps if str(step).strip()]
    if not ingredients and not steps:
        raise HomeAssistantError(translation_domain=DOMAIN, translation_key="photo_scan_failed")

    def _int(val: Any, default: int, minimum: int = 1) -> int:
        try:
            return max(minimum, int(val))
        except (TypeError, ValueError):
            return default

    prep = _int(data.get("preparation_min"), 15, 1)
    ready = _int(data.get("ready_in_min"), max(prep, 30), prep)
    servings = _int(data.get("servings"), 4, 1)

    recipe = from_simple(
        title,
        steps or [title],
        ingredients,
        description=str(data.get("description") or "").strip(),
        servings=servings,
        preparation_min=prep,
        ready_in_min=ready,
        language=language,
    )
    return {
        "recipe": asdict(recipe),
        "options": editor_options(language),
        "warnings": recipe.warnings,
    }


async def analyze_chat_photo(
    hass: HomeAssistant,
    context: Context,
    image_b64: str,
    user_text: str = "",
    language: str = "de-DE",
) -> str:
    """Analyze a photo sent in the Cooking Bot tab via Home Assistant's AI Task vision entity."""
    try:
        jpeg = await hass.async_add_executor_job(_prepare_scan_jpeg, image_b64)
    except ValueError as err:
        raise HomeAssistantError(translation_domain=DOMAIN, translation_key="cover_image_invalid") from err

    lang_hint = "German" if str(language).lower().startswith("de") else "English"
    user_hint = f"\nUser's question: {user_text}" if user_text else ""
    instructions = (
        f"Analyze this kitchen/cooking photo and answer concisely in {lang_hint}.{user_hint}\n"
        "Identify what the photo shows:\n"
        "1. If it shows ingredients / a fridge / pantry items: list every clearly visible ingredient "
        "as a clean comma-separated list under 'Ingredients:' so a recipe matcher can use them.\n"
        "2. If it shows a recipe / cookbook page: extract the title, servings, times, all ingredients "
        "with quantities, and all preparation steps.\n"
        "3. If it shows a cooked dish or cooking step: describe the dish, its apparent texture/state, "
        "and any details relevant for recipe adjustments.\n"
        "Stay factual and concise."
    )
    raw = await _run_vision_task(hass, context, jpeg, instructions)
    summary = str(raw or "").strip()
    if not summary:
        raise HomeAssistantError(translation_domain=DOMAIN, translation_key="photo_scan_failed")
    return summary[:4000]
