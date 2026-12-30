"""Authenticated account discovery, private recipe search and reviewed draft creation."""
from __future__ import annotations

import asyncio
import logging
from datetime import date, timedelta
from time import monotonic
from typing import Any, cast
from uuid import uuid4

import aiohttp
import voluptuous as vol
from homeassistant.auth.permissions.const import POLICY_CONTROL, POLICY_READ
from homeassistant.components import websocket_api
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import Context, HomeAssistant
from homeassistant.exceptions import HomeAssistantError, Unauthorized
from homeassistant.helpers import area_registry as ar, device_registry as dr, entity_registry as er
from homeassistant.helpers.storage import Store
from homeassistant.util import dt as dt_util

from .const import CONF_CHAT_AGENT, CONF_COMPANION_APP_ID, CONF_LIST_STYLE, CONF_REGION, CONF_SHOPPING_LIST, CONF_SKIP_STAPLES, CONF_SMART_PAIRINGS, DOMAIN, LIVE_MODEL, SERVICE_SEND_RECIPE

from .mcbridge.account import aisle, search_key, shopping_groups, planner_windows
from .mcbridge.client import McApiError, McClient
from .mcbridge.cover import default_cover, jpeg_bytes
from .mcbridge.local_list import (_number, ingredients_of, lines_from_steps, load_bring_articles, plan_compact,
                                  plan_local, scale_rows)
from .mcbridge.payload import STATUS_PRIVATE, build_payload, plain, recipe_from_api
from .mcbridge.steps import portionsgroesse_waehlen
from .mcbridge.translator import split_amounts
from .lidl_export import forget, remember
from .recipe_edit import edit_command, media_id, rewrite_would_lose
from .runtime import McRuntimeData, loaded_runtimes
from .wake import wake_switch

_LOGGER = logging.getLogger(__name__)

COMMAND = f"{DOMAIN}/recipes"


async def _mirror(runtime: McRuntimeData, action: str, msg: dict[str, Any], result: dict[str, Any]) -> None:
    """Carry an editor change into the store that IHateCooking syncs with. Never fail the save."""
    store = runtime.get("store")
    if store is None:
        return
    try:
        if action == "recipe_delete":
            await forget(store, int(result["deleted"]))
        else:
            recipe_id = result.get("recipe_id") or msg.get("recipe_id")
            await remember(store, await runtime["client"].get_own_recipe(int(str(recipe_id))))
    except (McApiError, aiohttp.ClientError, TimeoutError, KeyError, TypeError, ValueError) as err:
        _LOGGER.warning("MC export: saved recipe not passed on to IHateCooking: %s", err)


def account_allowed(hass: HomeAssistant, user: Any, entry_id: str, policy: str) -> bool:
    if not user:
        return False
    if user.is_admin:
        return True
    entity = er.async_get(hass).async_get_entity_id("sensor", DOMAIN, f"{entry_id}_own_recipes")
    return bool(entity and user.permissions.check_entity(entity, policy))


def _devices(hass: HomeAssistant, user: Any, entry: ConfigEntry, runtime: McRuntimeData) -> list[dict[str, Any]]:
    entry_id = entry.entry_id
    entities = er.async_get(hass)
    result = []
    for did, info in runtime["coordinator"].data["devices"].items():
        if info.get("modelName") != LIVE_MODEL:
            continue
        device = dr.async_get(hass).async_get_device_by_identifier((DOMAIN, did), entry_id)
        if not device:
            continue
        sensor = entities.async_get_entity_id("sensor", DOMAIN, f"{did}_recipe_request")
        kitchen = entities.async_get_entity_id("sensor", DOMAIN, f"{did}_kitchen_status")
        diagnostic = entities.async_get_entity_id("binary_sensor", DOMAIN, f"{did}_cloud_connection")
        if not user.is_admin:
            if diagnostic and not user.permissions.check_entity(diagnostic, POLICY_READ):
                diagnostic = None
            if sensor and not user.permissions.check_entity(sensor, POLICY_READ):
                sensor = None
            if kitchen and not user.permissions.check_entity(kitchen, POLICY_READ):
                kitchen = None
        if not (sensor or kitchen):
            continue
        control = user.is_admin or any(
            e.config_entry_id == entry_id and user.permissions.check_entity(e.entity_id, POLICY_CONTROL)
            for e in er.async_entries_for_device(entities, device.id)
        )
        name = device.name_by_user or device.name or "Monsieur Cuisine Smart"
        if device.area_id and (area := ar.async_get(hass).async_get_area(device.area_id)):
            name = f"{name} · {area.name}"
        pairing = entry.data.get(CONF_SMART_PAIRINGS, {}).get(did, {})
        paired = bool(pairing.get("token") and pairing.get("companion_id") == entry.data.get(CONF_COMPANION_APP_ID))
        result.append({"id": device.id, "name": name, "paired": paired, "sensor": sensor, "kitchen": kitchen,
                       "diagnostic": diagnostic, "control": control})
    return result


MAX_OWN_PAGES = 10

def _summary(recipe: dict[str, Any], source: str = "own") -> dict[str, Any]:
    # The private API returns thumbnail.landscapeMedia.url. Catalogue cards
    # can use thumbnail.landscape or a direct thumbnail URL.
    image = None
    for field in ("thumbnail", "detailsImage"):
        candidate = recipe.get(field)
        if isinstance(candidate, dict):
            media = candidate.get("landscapeMedia")
            candidate = media.get("url") if isinstance(media, dict) else candidate.get("landscape")
        if isinstance(candidate, str) and candidate.startswith("https://"):
            image = candidate
            break
    size: Any = recipe.get("servingSize") or next(iter(recipe.get("servingSizes") or []), {})
    return {"source": source, "duration": recipe.get("duration"),
            "serving": size.get("amount") if isinstance(size, dict) else None,
            "unit": size.get("servingUnit") if isinstance(size, dict) else None,
            "id": recipe.get("id"), "title": plain(recipe.get("title") or recipe.get("name")),
            "image": image, "web_url": recipe.get("url"), "translation_id": recipe.get("translationId"),
            "status": recipe.get("status")}


def _catalog_view(recipe: dict[str, Any]) -> dict[str, Any]:
    """A catalogue recipe with its ingredients, steps and device settings, for reading only."""
    size = portionsgroesse_waehlen(recipe, None) or {}
    steps = [{"title": plain(step.get("title") or step.get("name")), "text": plain(step.get("description")),
              **{key: step[key] for key in ("mode", "deviceSetting") if step.get(key)}}
             for step in size.get("steps") or []]
    rows = ingredients_of(size)
    ingredients = [" ".join(part for part in row if part) for row in rows]
    return {"id": recipe.get("id"), "title": plain(recipe.get("title") or recipe.get("name")),
            "source": recipe.get("source"), "servings": size.get("amount"),
            "serving_unit": plain(size.get("unit") or size.get("servingUnit")),
            "preparation_min": size.get("preparationTime"), "ready_in_min": size.get("readyInTime"),
            "ratings": {key: value for key, value in recipe.items()
                        if any(word in key.lower() for word in ("rating", "review", "score", "like", "cooked"))},
            # The same lines in parts, so the panel can scale the amounts to another number of servings.
            "ingredients": ingredients, "ingredient_rows": [{"amount": a, "unit": u, "name": n} for a, u, n in rows],
            "steps": steps, "fields": sorted(recipe)}


def _shopping_view(shopping: dict[str, Any] | None) -> dict[str, Any]:
    """The shopping list as the panel shows it, with a fingerprint of exactly that view.

    Clearing sends the fingerprint back, so it cannot remove lines the person has not seen."""
    import hashlib
    import json
    categories, recipes = shopping_groups(shopping)

    def serialize(groups: list[Any], with_aisle: bool) -> list[dict[str, Any]]:
        return [{"name": name,
                 **({} if with_aisle else {"id": next((ref[1] for item in items for ref in item.refs if ref[0] == "r"), None)}),
                 "items": [{"text": item.summary, "done": item.ticked, "uid": item.uid if with_aisle and item.refs else None,
                            **({"aisle": aisle(name, item.summary)} if with_aisle else {})}
                           for item in items]}
                for name, items in groups]
    view: dict[str, Any] = {"categories": serialize(categories, True), "recipes": serialize(recipes, False)}
    view["version"] = hashlib.sha256(json.dumps(view, sort_keys=True).encode()).hexdigest()[:16]
    view["listed"] = [(entry.get("recipe") or {}).get("id") for entry in (shopping or {}).get("shoppingListRecipes") or []]
    return view


def _refused(err: McApiError) -> None:
    _LOGGER.warning("The shopping list refused recipes: HTTP %s, code %s, %s %s",
                    err.status, err.code, err.message, str(err.data or "")[:300])


# To-do platforms whose apps show an item's description as its amount.
COMPACT_LISTS = {"bring"}


def _may_control(hass: HomeAssistant, user: Any, entity: str | None) -> bool:
    return bool(user.is_admin) or bool(entity and user.permissions.check_entity(entity, POLICY_CONTROL))


async def _add_recipes(
    hass: HomeAssistant, connection: Any, msg: dict[str, Any], account: str, runtime: McRuntimeData
) -> dict[str, Any]:
    """Add the chosen recipes to the Home Assistant list, the manufacturer's list, or both."""
    targets, recipe_ids = msg.get("targets") or ["lidl"], list(dict.fromkeys(msg["recipe_ids"]))
    user, target = connection.user, msg.get("target")
    servings = msg.get("servings")
    if servings is not None and len(recipe_ids) != 1:
        # One number of servings fits one recipe; for several, each keeps its own.
        raise HomeAssistantError(translation_domain=DOMAIN, translation_key="recipe_data_invalid")
    if not target and "local" in targets:
        # The list chosen in the integration's options, for example Bring!.
        config_entry = hass.config_entries.async_get_entry(account)
        target = config_entry.options.get(CONF_SHOPPING_LIST) if config_entry else None
    # Check every permission before anything is written.
    if "lidl" in targets and not user.is_admin:
        own_list = er.async_get(hass).async_get_entity_id("todo", DOMAIN, f"{account}_shopping_list")
        if not _may_control(hass, user, own_list):
            raise Unauthorized
    if "local" in targets:
        entity_entry = er.async_get(hass).async_get(target) if target else None
        state = hass.states.get(target) if target and target.startswith("todo.") else None
        # Items need to be created, changed and described (to-do feature bits 1, 4 and 64).
        if (state is None or (entity_entry and entity_entry.platform == DOMAIN)
                or int(state.attributes.get("supported_features") or 0) & 69 != 69):
            raise HomeAssistantError(translation_domain=DOMAIN, translation_key="recipe_data_invalid")
        if not _may_control(hass, user, target):
            raise Unauthorized
    result: dict[str, Any] = {}
    # The Home Assistant list first: it must not depend on the cloud accepting anything.
    if "local" in targets:
        result["local"] = await _add_to_local(hass, connection.context(msg), account,
                                              runtime["client"], recipe_ids, str(target), servings)
    if "lidl" in targets:
        try:
            result["lidl"] = await _add_to_shopping(hass, runtime, recipe_ids)
        except HomeAssistantError as err:
            if "local" not in result:
                raise
            result["lidl"] = {"error": err.translation_key or "shopping_write_failed"}
    return result


async def _read_recipe(client: McClient, recipe_id: int) -> dict[str, Any]:
    try:
        return await client.get_recipe(recipe_id, web=True)
    except McApiError:
        return await client.get_own_recipe(recipe_id)


async def _add_to_local(
    hass: HomeAssistant, context: Context, account: str, client: McClient, recipe_ids: list[int], target: str,
    servings: int | None = None,
) -> dict[str, Any]:
    recipes, failed, from_steps, staples = [], 0, 0, 0
    account_entry = hass.config_entries.async_get_entry(account)
    options = account_entry.options if account_entry else {}
    for rid in recipe_ids:
        try:
            recipe = await _read_recipe(client, rid)
            size = portionsgroesse_waehlen(recipe, None) or {}
            rows = ingredients_of(size)
            if not rows:
                _LOGGER.warning("No ingredient list in recipe %s; serving size fields: %s", rid, sorted(size))
                rows = lines_from_steps(size)
                from_steps += bool(rows)
            if not rows:
                failed += 1
                continue
            base = _number(str(size.get("amount") or ""))
            if servings and base:
                rows = scale_rows(rows, servings / base)
            if options.get(CONF_SKIP_STAPLES):
                # Salt, pepper, oil, dried herbs: usually at home (option).
                kept = [row for row in rows if aisle(None, row[2]) != "staples"]
                staples += len(rows) - len(kept)
                rows = kept
            recipes.append((rid, " ".join(plain(recipe.get("title") or recipe.get("name") or str(rid)).split()), rows))
        except (McApiError, aiohttp.ClientError, TimeoutError, KeyError, TypeError, AttributeError):
            failed += 1
    listing: Any = await hass.services.async_call("todo", "get_items", {"entity_id": target},
                                                  blocking=True, return_response=True, context=context)
    items = (listing or {}).get(target, {}).get("items", [])
    entry = er.async_get(hass).async_get(target)
    ledger_store: Store[dict[str, Any]] | None = None
    ledgers: dict[str, Any] = {}
    style = options.get(CONF_LIST_STYLE, "auto")
    if style == "products" or (style == "auto" and entry and entry.platform in COMPACT_LISTS):
        # Shopping apps show the description as the amount: plain names, bookkeeping kept here.
        ledger_store = Store(hass, 1, f"{DOMAIN}.shopping_ledger")
        ledgers = await ledger_store.async_load() or {}
        await hass.async_add_executor_job(load_bring_articles)
        plan, ledgers[target] = plan_compact(recipes, items, ledgers.get(target) or {})
    else:
        plan = plan_local(account, recipes, items)
    for item in plan.update:
        await hass.services.async_call("todo", "update_item", {
            "entity_id": target, "item": item["uid"], "rename": item["summary"],
            "description": item["description"]}, blocking=True, context=context)
    for item in plan.add:
        await hass.services.async_call("todo", "add_item", {
            "entity_id": target, "item": item["summary"], "description": item["description"]},
            blocking=True, context=context)
    if ledger_store is not None:
        await ledger_store.async_save(ledgers)
    return {"added": len(plan.add), "updated": len(plan.update), "unchanged": plan.unchanged,
            "recipes": len(recipes), "failed": failed, "from_steps": from_steps, "skipped_staples": staples}


async def _add_to_shopping(hass: HomeAssistant, runtime: McRuntimeData, recipe_ids: list[int]) -> dict[str, Any]:
    """Put the chosen recipes on the manufacturer's list; recipes already there are left alone."""
    client = runtime["client"]
    await runtime["account"].async_refresh()
    current = (runtime["account"].data or {}).get("shopping")
    if current is None:
        raise HomeAssistantError(translation_domain=DOMAIN, translation_key="shopping_unavailable")
    listed = {(entry.get("recipe") or {}).get("id") for entry in current.get("shoppingListRecipes") or []}
    wanted = [rid for rid in dict.fromkeys(recipe_ids) if rid not in listed]
    items: list[dict[str, Any]] = []
    failed = 0
    for rid in wanted:
        try:
            recipe = await _read_recipe(client, rid)
            # The cloud takes the serving size id as text only, as the website sends it.
            chosen_size = portionsgroesse_waehlen(recipe, None)
            if not chosen_size:
                raise KeyError("id")
            items.append({"recipeId": rid, "servingSizeId": str(chosen_size["id"])})
        except (McApiError, aiohttp.ClientError, TimeoutError, KeyError, TypeError):
            failed += 1
    added = 0
    if items:
        full = False
        try:
            for number, item in enumerate(items):
                try:
                    await client.add_shopping_recipe(item["recipeId"], item["servingSizeId"])
                    added += 1
                except McApiError as err:
                    _refused(err)
                    full = str(err.code) == "20510"
                    # A full list takes nothing more; another refusal concerns that recipe only.
                    failed += len(items) - number if full else 1
                    if full:
                        break
        except (aiohttp.ClientError, TimeoutError) as err:
            raise HomeAssistantError(translation_domain=DOMAIN, translation_key="shopping_write_failed") from err
        finally:
            await runtime["account"].async_refresh()
        if not added:
            key = "shopping_full" if full else "shopping_write_failed"
            raise HomeAssistantError(translation_domain=DOMAIN, translation_key=key)
    return {"added": added, "failed": failed, "skipped": len(set(recipe_ids)) - len(wanted)}


def _journal(hass: HomeAssistant, entry_id: str) -> tuple[asyncio.Lock, Store[dict[str, Any]]]:
    journals: dict[str, tuple[asyncio.Lock, Store[dict[str, Any]]]] = hass.data.setdefault(f"{DOMAIN}_draft_journals", {})
    if entry_id not in journals:
        journal: Store[dict[str, Any]] = Store(hass, 1, f"{DOMAIN}.draft.{entry_id}", private=True, atomic_writes=True)
        journals[entry_id] = (asyncio.Lock(), journal)
    return journals[entry_id]


# The panel's fields; the Home Assistant actions in recipe_services.py reuse them.
PANEL_FIELDS = {
    vol.Required("action"): vol.In(("accounts", "language_check", "shopping", "planner", "search", "preview", "save", "recover",
                                     "remove_recipe", "clear", "lists", "list_recipes", "list_add", "list_remove",
                                     "list_create", "list_rename", "list_delete", "list_memberships", "cover", "recipe_get", "recipe_save",
                                     "recipe_new", "recipe_create",
                                     "recipe_delete", "catalog_get", "shopping_add",
                                     "planner_add", "planner_move", "planner_remove",
                                     "pantry_match", "pantry_add_missing", "recipe_from_photo",
                                     "recipe_note_get", "recipe_note_set", "cook_history",
                                     "chats", "chat_get", "chat_send", "chat_rename", "chat_delete",
                                     "skills_list", "skill_get", "skill_save", "skill_delete")),
    vol.Optional("recipe_ids"): vol.All([int], vol.Length(min=1, max=30)),
    vol.Optional("targets", default=["lidl"]): vol.All([vol.In(("lidl", "local"))], vol.Length(min=1, max=2)),
    vol.Optional("target"): str,
    vol.Optional("servings"): vol.All(int, vol.Range(min=1, max=99)),
    vol.Optional("new_cover", default=False): bool,
    vol.Optional("split_amounts", default=False): bool,
    vol.Optional("list_id"): vol.All(int, vol.Range(min=0)),
    vol.Optional("recipe_id"): int, vol.Optional("translation_id"): int,
    vol.Optional("entry_id"): int,
    vol.Optional("day"): vol.All(str, vol.Match(r"^\d{4}-\d{2}-\d{2}$")),
    vol.Optional("name"): vol.All(str, vol.Length(min=1, max=100)),
    vol.Optional("recipe_item"): int, vol.Optional("version"): str,
    vol.Optional("account"): str, vol.Optional("query", default=""): vol.All(str, vol.Length(max=200)),
    vol.Optional("include_catalog", default=False): bool,
    vol.Optional("page", default=1): vol.All(int, vol.Range(min=1)),
    vol.Optional("private", default=False): bool,
    vol.Optional("private_cover"): dict, vol.Optional("recipe"): dict,
    vol.Optional("url"): str, vol.Optional("token"): str,
    vol.Optional("chat_id"): vol.All(str, vol.Length(max=40)), vol.Optional("text"): vol.All(str, vol.Length(max=4000)),
    vol.Optional("agent_id"): vol.All(str, vol.Length(max=255)), vol.Optional("language"): vol.All(str, vol.Length(max=20)),
    vol.Optional("skill"): vol.All(str, vol.Match(r"^[a-z0-9][a-z0-9_-]{0,49}$")),
    vol.Optional("content"): vol.All(str, vol.Length(max=32768)),
    vol.Optional("have"): vol.Any(vol.All(str, vol.Length(max=500)), vol.All([str], vol.Length(max=50))),
    vol.Optional("max_missing", default=10): vol.All(int, vol.Range(min=0, max=50)),
    vol.Optional("missing"): vol.All([dict], vol.Length(min=1, max=100)),
    vol.Optional("recipe_title"): vol.All(str, vol.Length(max=200)),
    vol.Optional("image"): vol.All(str, vol.Length(min=16, max=14_000_000)),
    vol.Optional("note"): vol.All(str, vol.Length(max=2000)),
    vol.Optional("rating"): vol.All(int, vol.Range(min=0, max=5)),
}


@websocket_api.websocket_command(
    {vol.Required("type"): COMMAND, **PANEL_FIELDS}  # type: ignore[dict-item]  # HA accepts voluptuous markers at runtime
)
@websocket_api.async_response
async def panel_command(hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]) -> None:
    await run_command(hass, connection, msg)


async def run_command(hass: HomeAssistant, connection: Any, msg: dict[str, Any]) -> None:
    """One panel command; the result goes to ``connection.send_result``."""
    action = msg["action"]
    user = connection.user
    loaded = loaded_runtimes(hass)
    if action == "accounts":
        accounts = [{"id": entry.entry_id, "name": entry.title, "region": entry.data.get(CONF_REGION),
                     "write": account_allowed(hass, user, entry.entry_id, POLICY_CONTROL),
                     "admin": bool(user.is_admin),
                     "list": er.async_get(hass).async_get_entity_id("todo", DOMAIN, f"{entry.entry_id}_shopping_list"),
                     "devices": _devices(hass, user, entry, loaded[entry.entry_id]),
                     "wake": wake_switch(entry) is not None,
                     "chat_agent": entry.options.get(CONF_CHAT_AGENT),
                     "shopping_list": entry.options.get(CONF_SHOPPING_LIST)}
                    for entry in hass.config_entries.async_entries(DOMAIN)
                    if entry.entry_id in loaded and account_allowed(hass, user, entry.entry_id, POLICY_READ)]
        connection.send_result(msg["id"], accounts)
        return
    if action.startswith("chat"):
        # The Cooking bot tab: the user's own chats with a conversation agent.
        if msg.get("account") not in loaded or not account_allowed(hass, user, msg["account"], POLICY_READ):
            raise Unauthorized
        from .chat import chat_command
        connection.send_result(msg["id"], await chat_command(hass, user, connection.context(msg), msg))
        return
    if action.startswith("skill"):
        if msg.get("account") not in loaded or not account_allowed(hass, user, msg["account"], POLICY_READ):
            raise Unauthorized
        from .skills import delete_skill, list_skills, read_skill, save_skill
        if action == "skills_list":
            connection.send_result(msg["id"], {"skills": await list_skills(hass)})
            return
        slug = msg.get("skill")
        if not slug:
            raise HomeAssistantError("Skill name is required")
        if action == "skill_get":
            skill = await read_skill(hass, slug)
            if skill is None:
                raise HomeAssistantError("Skill not found")
            connection.send_result(msg["id"], skill)
            return
        if not user.is_admin:
            raise Unauthorized
        if action == "skill_save":
            connection.send_result(msg["id"], await save_skill(hass, slug, msg.get("content") or ""))
            return
        if action == "skill_delete":
            connection.send_result(msg["id"], {"deleted": await delete_skill(hass, slug)})
            return

    account = msg.get("account")
    if (not isinstance(account, str) or account not in loaded
            or not any(entry.entry_id == account for entry in hass.config_entries.async_entries(DOMAIN))
            or not account_allowed(hass, user, account, POLICY_READ)):
        raise Unauthorized
    runtime = loaded[account]
    if action == "shopping_add":
        if not msg.get("recipe_ids"):
            raise HomeAssistantError(translation_domain=DOMAIN, translation_key="recipe_data_invalid")
        connection.send_result(msg["id"], await _add_recipes(hass, connection, msg, account, runtime))
        return
    if action in ("remove_recipe", "clear"):
        # Writing the manufacturer list needs control of the account's shopping list entity.
        if not user.is_admin:
            entity = er.async_get(hass).async_get_entity_id("todo", DOMAIN, f"{account}_shopping_list")
            if not (entity and user.permissions.check_entity(entity, POLICY_CONTROL)):
                raise Unauthorized
        client = runtime["client"]
        # Compare with the list as it is now, not with a cache up to two minutes old.
        await runtime["account"].async_refresh()
        current = (runtime["account"].data or {}).get("shopping")
        if current is None:
            raise HomeAssistantError(translation_domain=DOMAIN, translation_key="shopping_unavailable")
        listed = current.get("shoppingListRecipes") or []
        # Clearing applies only to the list the person saw; a recipe must be on this account's list.
        if (action == "clear" and msg.get("version") != _shopping_view(current)["version"]) or (
                action == "remove_recipe" and (msg.get("recipe_item") is None
                                               or msg["recipe_item"] not in {entry.get("id") for entry in listed})):
            raise HomeAssistantError(translation_domain=DOMAIN, translation_key="shopping_list_changed")
        try:
            if action == "clear":
                await client.clear_shopping_list()
            else:
                await client.remove_shopping_recipe(msg["recipe_item"])
        except (McApiError, aiohttp.ClientError, TimeoutError) as err:
            raise HomeAssistantError(translation_domain=DOMAIN, translation_key="shopping_write_failed") from err
        finally:
            await runtime["account"].async_refresh()
        connection.send_result(msg["id"], {"done": True})
        return
    if action in ("recipe_new", "recipe_get", "recipe_save", "recipe_create", "recipe_delete"):
        if not account_allowed(hass, user, account, POLICY_CONTROL):
            raise Unauthorized
        edited = await edit_command(hass, runtime["client"], msg)
        from .kitchen_store import LocalMcClient
        if action in ("recipe_save", "recipe_delete") and isinstance(runtime["client"], LocalMcClient):
            # The planner shows the recipe's name. A Lidl account asks its cloud again on schedule.
            await runtime["account"].async_refresh()
        connection.send_result(msg["id"], edited)
        if action in ("recipe_save", "recipe_create", "recipe_delete"):
            await _mirror(runtime, action, msg, edited)
            await runtime["coordinator"].async_request_refresh()
        return
    if action == "catalog_get":
        if msg.get("recipe_id") is None:
            raise HomeAssistantError(translation_domain=DOMAIN, translation_key="recipe_data_invalid")
        try:
            recipe = await runtime["client"].get_recipe(msg["recipe_id"], web=True)
        except (McApiError, aiohttp.ClientError, TimeoutError, KeyError) as err:
            raise HomeAssistantError(translation_domain=DOMAIN, translation_key="recipe_list_unavailable") from err
        connection.send_result(msg["id"], _catalog_view(recipe))
        return
    if action == "cover":
        if not account_allowed(hass, user, account, POLICY_CONTROL):
            raise Unauthorized
        connection.send_result(msg["id"], await _replace_cover(hass, runtime["client"], msg))
        await runtime["coordinator"].async_request_refresh()
        return
    if action == "pantry_match":
        from .pantry_index import find_pantry_matches
        res = await find_pantry_matches(
            hass, account, runtime["client"], msg.get("have") or "",
            max_missing=int(msg.get("max_missing", 10)),
        )
        connection.send_result(msg["id"], res)
        return
    if action == "pantry_add_missing":
        missing_items = msg.get("missing") or []
        if not missing_items:
            raise HomeAssistantError(translation_domain=DOMAIN, translation_key="recipe_data_invalid")
        target = msg.get("target")
        if not target:
            cfg = hass.config_entries.async_get_entry(account)
            target = cfg.options.get(CONF_SHOPPING_LIST) if cfg else None
        entity_entry = er.async_get(hass).async_get(target) if target else None
        state = hass.states.get(target) if target and target.startswith("todo.") else None
        if (state is None or (entity_entry and entity_entry.platform == DOMAIN)
                or int(state.attributes.get("supported_features") or 0) & 69 != 69):
            raise HomeAssistantError(translation_domain=DOMAIN, translation_key="recipe_data_invalid")
        target_id = str(target)
        if not _may_control(hass, user, target_id):
            raise Unauthorized
        rows = [(str(item.get("amount") or ""), str(item.get("unit") or ""), str(item.get("name") or ""))
                for item in missing_items if str(item.get("name") or "").strip()]
        if not rows:
            raise HomeAssistantError(translation_domain=DOMAIN, translation_key="recipe_data_invalid")
        pantry_rid = int(msg.get("recipe_id") or 0)
        pantry_title = str(msg.get("recipe_title") or pantry_rid or "Rezept")
        account_entry = hass.config_entries.async_get_entry(account)
        options = account_entry.options if account_entry else {}
        ctx = connection.context(msg)
        listing: Any = await hass.services.async_call("todo", "get_items", {"entity_id": target_id},
                                                      blocking=True, return_response=True, context=ctx)
        existing_items = (listing or {}).get(target_id, {}).get("items", [])
        ledger_store: Store[dict[str, Any]] | None = None
        ledgers: dict[str, Any] = {}
        style = options.get(CONF_LIST_STYLE, "auto")
        if style == "products" or (style == "auto" and entity_entry and entity_entry.platform in COMPACT_LISTS):
            ledger_store = Store(hass, 1, f"{DOMAIN}.shopping_ledger")
            ledgers = await ledger_store.async_load() or {}
            await hass.async_add_executor_job(load_bring_articles)
            plan, ledgers[target_id] = plan_compact([(pantry_rid, pantry_title, rows)], existing_items, ledgers.get(target_id) or {})
        else:
            plan = plan_local(account, [(pantry_rid, pantry_title, rows)], existing_items)
        for item in plan.update:
            await hass.services.async_call("todo", "update_item", {
                "entity_id": target_id, "item": item["uid"], "rename": item["summary"],
                "description": item["description"]}, blocking=True, context=ctx)
        for item in plan.add:
            await hass.services.async_call("todo", "add_item", {
                "entity_id": target_id, "item": item["summary"], "description": item["description"]},
                blocking=True, context=ctx)
        if ledger_store is not None:
            await ledger_store.async_save(ledgers)
        connection.send_result(msg["id"], {"added": len(plan.add), "updated": len(plan.update), "unchanged": plan.unchanged})
        return
    if action == "recipe_from_photo":
        if not account_allowed(hass, user, account, POLICY_CONTROL):
            raise Unauthorized
        image_b64 = msg.get("image")
        if not image_b64:
            raise HomeAssistantError(translation_domain=DOMAIN, translation_key="cover_image_invalid")
        from .pantry_index import extract_recipe_from_photo
        res = await extract_recipe_from_photo(
            hass, connection.context(msg), image_b64,
            language=msg.get("language") or runtime["client"].language,
        )
        connection.send_result(msg["id"], res)
        return
    if action in ("recipe_note_get", "recipe_note_set", "cook_history"):
        from .kitchen_store import KitchenStore
        store = runtime.get("store") or KitchenStore(hass, account)
        if action == "cook_history":
            connection.send_result(msg["id"], {"history": await store.history()})
            return
        if msg.get("recipe_id") is None:
            raise HomeAssistantError(translation_domain=DOMAIN, translation_key="recipe_data_invalid")
        if action == "recipe_note_get":
            connection.send_result(msg["id"], await store.get_note(msg["recipe_id"]))
            return
        if not account_allowed(hass, user, account, POLICY_CONTROL):
            raise Unauthorized
        updated = await store.set_note(msg["recipe_id"], note=msg.get("note"), rating=msg.get("rating"))
        connection.send_result(msg["id"], updated)
        return
    if action in ("planner_add", "planner_move", "planner_remove"):
        if not account_allowed(hass, user, account, POLICY_CONTROL):
            raise Unauthorized
        client = runtime["client"]
        today = dt_util.now().date()
        try:
            if action in ("planner_add", "planner_move"):
                day = date.fromisoformat(msg.get("day") or "")
                if day < today - timedelta(days=7) or day > today + timedelta(days=400):
                    raise ValueError("Planner day out of range")
            if action == "planner_add":
                recipe_id = msg.get("recipe_id")
                if not isinstance(recipe_id, int) or recipe_id < 1:
                    raise ValueError("Missing recipe_id")
                await client.plan_recipe(recipe_id, day)
            else:
                entry_id = msg.get("entry_id")
                if not isinstance(entry_id, int) or entry_id < 1:
                    raise ValueError("Missing entry_id")
                if action == "planner_move":
                    await client.change_planned([{"id": entry_id, "plannedTime": f"{day.isoformat()} 00:00:00", "status": True}])
                else:
                    await client.change_planned([{"id": entry_id, "status": False}])
        except (McApiError, aiohttp.ClientError, TimeoutError, ValueError) as err:
            raise HomeAssistantError(translation_domain=DOMAIN, translation_key="planner_write_failed") from err
        await runtime["account"].async_refresh()
        connection.send_result(msg["id"], {"done": True})
        return
    if action.startswith("list"):
        connection.send_result(msg["id"], await _list_command(hass, user, account, runtime["client"], msg))
        return
    lock, journal = _journal(hass, account)

    async def send(data: dict[str, Any]) -> dict[str, Any]:
        res: Any = await hass.services.async_call(
            DOMAIN, SERVICE_SEND_RECIPE,
            {"config_entry_id": account, **data}, blocking=True, return_response=True,
            context=connection.context(msg))
        return cast(dict[str, Any], res)

    shopping = None
    can_read_list = False
    if action in ("shopping", "search"):
        can_read_list = bool(user.is_admin)
        if not can_read_list:
            entity = er.async_get(hass).async_get_entity_id("todo", DOMAIN, f"{account}_shopping_list")
            can_read_list = bool(entity and user.permissions.check_entity(entity, POLICY_READ))
        if can_read_list:
            shopping = (runtime["account"].data or {}).get("shopping")
    planner = None
    can_read_plan = False
    if action in ("planner", "search"):
        can_read_plan = bool(user.is_admin)
        if not can_read_plan:
            entity = er.async_get(hass).async_get_entity_id("calendar", DOMAIN, f"{account}_weekly_planner")
            can_read_plan = bool(entity and user.permissions.check_entity(entity, POLICY_READ))
        if can_read_plan:
            planner = (runtime["account"].data or {}).get("planner")
    result: Any
    if action == "language_check":
        if not user.is_admin:
            raise Unauthorized
        result = {}
        day = dt_util.now().date()
        windows = list(planner_windows(day, day + timedelta(days=30), dt_util.DEFAULT_TIME_ZONE))
        for language in ("en-US", "de-DE", "ro-RO"):
            reader = runtime["client"].localized(language)
            own = await reader.list_own_recipes(size=1)
            lists = await reader.get_shopping_list()
            planned: set[Any] = set()
            for start, end in windows:
                batch = await reader.get_weekly_planner(start, end)
                planned.update(row["id"] for row in batch["weeklyPlanner"] if row.get("id") is not None)
            result[language] = {"own_recipes": own["total"], "planner_entries": len(planned),
                                "shopping_recipes": len(lists.get("shoppingListRecipes") or [])}
    elif action == "planner":
        if not can_read_plan:
            raise Unauthorized
        if planner is None:
            raise HomeAssistantError(translation_domain=DOMAIN, translation_key="planner_unavailable")
        result = sorted([{**_summary(row.get("recipe") or {}, "planner"),
                          "entry_id": row.get("id"),
                          "day": str(row["plannedTime"])[:10],
                          "title": plain((row.get("recipe") or {}).get("name"))}
                         for row in planner if row.get("plannedTime")], key=lambda item: item["day"])
    elif action == "shopping":
        if not can_read_list:
            raise Unauthorized
        if shopping is None:
            raise HomeAssistantError(translation_domain=DOMAIN, translation_key="shopping_unavailable")
        result = _shopping_view(shopping)
    elif action == "search":
        needle = search_key(msg["query"])
        page = msg["page"]
        try:
            # The cloud counts trashed recipes in its total and pages, but leaves them out of the
            # answers. So read every page (at most ten, 300 entries) and count and page here.
            data = await runtime["client"].list_own_recipes(query="", page=1, size=30)
            items = [_summary(r) for r in data["recipes"]]
            for number in range(2, min((data["total"] + 29) // 30, MAX_OWN_PAGES) + 1):
                batch = await runtime["client"].list_own_recipes(query="", page=number, size=30)
                items.extend(_summary(r) for r in batch["recipes"])
        except (McApiError, aiohttp.ClientError, TimeoutError) as err:
            raise HomeAssistantError(translation_domain=DOMAIN, translation_key="recipe_list_unavailable") from err
        if needle:
            for source, entries in (("shopping", (shopping or {}).get("shoppingListRecipes")), ("planner", planner)):
                for entry in entries or []:
                    items.append(_summary(entry.get("recipe") or {}, source))
            matched: dict[str, dict[str, Any]] = {}
            for item in items:
                title = search_key(item["title"] or "")
                if item["id"] and all(word in title for word in needle.split()):
                    existing = matched.setdefault(str(item["id"]), item)
                    for field in ("image", "duration", "serving", "unit", "web_url"):
                        if not existing.get(field):
                            existing[field] = item.get(field)
            ordered = sorted(matched.values(), key=lambda item: (
                search_key(item["title"]) != needle, not search_key(item["title"]).startswith(needle),
                search_key(item["title"]), str(item["id"])))
            items = ordered
        total = len(items)
        items = items[(page - 1) * 30:page * 30]
        has_more = page * 30 < total
        incomplete = []
        if needle and msg.get("include_catalog"):
            client = runtime["client"]
            try:
                favorites = {str(r["id"]): r for r in await client.favorite_recipes() if r.get("id")}
            except (ValueError, McApiError, aiohttp.ClientError, TimeoutError):
                favorites = {}
                incomplete.append("favorite")
            for rid, r in favorites.items():
                fav = _summary(r, "favorite")
                if all(word in search_key(fav["title"] or "") for word in needle.split()):
                    matched.setdefault(rid, fav)
            # Household matches stay together on the first page. Suppress their IDs
            # on every catalogue page, preserving the manufacturer's pagination.
            items = list(matched.values()) if page == 1 else []
            try:
                catalog = await client.search_catalog(msg["query"], page)
                for r in catalog["recipes"]:
                    rid = str(r["id"])
                    kind = {"member": "community", "official": "official"}.get(r.get("source"), "catalog")
                    if rid in matched:
                        matched[rid]["catalog_source"] = kind
                        if not matched[rid].get("web_url"):
                            matched[rid]["web_url"] = r.get("url")
                    else:
                        items.append(_summary(r, kind))
                has_more = page < catalog["totalPage"]
            except (McApiError, aiohttp.ClientError, TimeoutError):
                incomplete.append("catalog")
                has_more = False
            for item in items:
                item["favorite"] = str(item["id"]) in favorites
            total = len(items)
        pending = await journal.async_load()
        review = None
        if pending:
            review = {"title": pending["title"]}
            if msg["query"].strip() == pending["title"].strip() and account_allowed(hass, user, account, POLICY_CONTROL):
                review["token"] = pending["token"]
        result = {"items": items, "total": total,
                  "pending": review, "has_more": has_more, "incomplete": incomplete}
    elif action == "preview":
        preview_source: dict[str, Any] = {"recipe": msg["recipe"]} if "recipe" in msg else {"url": msg["url"]}
        preview = await send({**preview_source, "dry_run": True})
        reviewed = preview_source.get("recipe") or preview["recipe"]
        token = uuid4().hex
        runtime.setdefault("panel_previews", {})[user.id] = (
            token, monotonic(), preview["title"], reviewed)
        result = {"preview": preview["preview"], "token": token, "recipe": reviewed}
    else:
        if not account_allowed(hass, user, account, POLICY_CONTROL):
            raise Unauthorized
        async with lock:
            pending = await journal.async_load()
            if action == "recover":
                if not pending or msg.get("token") != pending["token"]:
                    raise HomeAssistantError(translation_domain=DOMAIN, translation_key="draft_changed")
                await journal.async_remove()
                result = {}
            else:
                saved_preview = runtime.get("panel_previews", {}).get(user.id)
                if (pending or not saved_preview or saved_preview[0] != msg.get("token")
                        or monotonic() - saved_preview[1] > 1800):
                    raise HomeAssistantError(translation_domain=DOMAIN, translation_key="preview_expired")
                del runtime["panel_previews"][user.id]
                # Persist before the POST. A lost reply or restart requires reconciliation.
                marker = {"token": uuid4().hex, "title": saved_preview[2]}
                await journal.async_save(marker)
                if await journal.async_load() != marker:
                    raise HomeAssistantError(translation_domain=DOMAIN, translation_key="draft_journal_unavailable")
                if loaded_runtimes(hass).get(account) is not runtime:
                    await journal.async_remove()
                    raise HomeAssistantError(translation_domain=DOMAIN, translation_key="preview_expired")
                extra = {}
                if msg.get("private"):
                    extra["private"] = True
                if "private_cover" in msg:
                    extra["private_cover"] = msg["private_cover"]
                result = await send({"recipe": saved_preview[3], "dry_run": False, **extra})
                if not result.get("recipe_id"):
                    raise HomeAssistantError(translation_domain=DOMAIN, translation_key="draft_unknown")
                await journal.async_remove()
    connection.send_result(msg["id"], result)


async def _replace_cover(hass: HomeAssistant, client: McClient, msg: dict[str, Any]) -> dict[str, Any]:
    """Give an own recipe a new photo: upload both sizes and save the recipe with them."""
    cover = msg.get("private_cover")
    if msg.get("recipe_id") is None:
        raise HomeAssistantError(translation_domain=DOMAIN, translation_key="invalid_cover")
    images = None
    if cover is not None:
        try:
            images = {role: jpeg_bytes(cover.get(role)) for role in ("details", "thumbnail")}
        except ValueError as err:
            raise HomeAssistantError(translation_domain=DOMAIN, translation_key="invalid_cover") from err
    ai_generated = bool(cover and cover.get("ai_generated"))
    recipe_id = int(msg["recipe_id"])
    try:
        stored = await client.get_own_recipe(recipe_id)
        if rewrite_would_lose(stored):
            raise HomeAssistantError(translation_domain=DOMAIN, translation_key="photo_would_lose_data")
        # The Smart shows only private recipes, never drafts. A new photo, or "publish", makes it private.
        size = (stored.get("servingSizes") or [{}])[0]
        if (size.get("preparationTime") or 0) < 1 or (size.get("readyInTime") or 0) < 1:
            raise HomeAssistantError(translation_domain=DOMAIN, translation_key="recipe_times_required")
        kept = {field: media_id(stored.get(field)) for field in ("detailsImage", "thumbnail")}
        publish_only = images is None and msg.get("private") and all(kept.values())
        if publish_only:
            payload = build_payload(recipe_from_api(stored), status=STATUS_PRIVATE, existing=stored)
            for field, image_id in kept.items():
                payload[field] = {"landscapeMediaId": image_id, "portraitMediaId": None,
                                  "portraitIsAiGenerated": False, "landscapeIsAiGenerated": False}
            await client.update_recipe(recipe_id, payload)
            stored = await client.get_own_recipe(recipe_id)
            return {"image": _summary(stored)["image"], "status": stored.get("status")}
        recipe = recipe_from_api(stored)
        if images is None:
            # No picture sent: repair a generated recipe, with the plain cover and the amounts
            # in steps that the Smart shows.
            images = await hass.async_add_executor_job(default_cover)
            recipe.steps = split_amounts(recipe.steps)
        # The same round trip the private save uses: read, rebuild, write with the new images.
        payload = build_payload(recipe, status=STATUS_PRIVATE, existing=stored)
        for role, field in (("details", "detailsImage"), ("thumbnail", "thumbnail")):
            image_id = await client.upload_cover(images[role], role)
            payload[field] = {"landscapeMediaId": image_id, "portraitMediaId": None,
                              "portraitIsAiGenerated": ai_generated, "landscapeIsAiGenerated": ai_generated}
        await client.update_recipe(recipe_id, payload)
        stored = await client.get_own_recipe(recipe_id)
    except (McApiError, ValueError, KeyError, TypeError, aiohttp.ClientError, TimeoutError) as err:
        raise HomeAssistantError(translation_domain=DOMAIN, translation_key="recipe_save_failed") from err
    return {"image": _summary(stored)["image"], "status": stored.get("status")}


async def _list_command(hass: HomeAssistant, user: Any, account: str, client: McClient, msg: dict[str, Any]) -> Any:
    """Favourites and own recipe lists (the app's bookmarks)."""
    action = msg["action"]
    if action not in ("lists", "list_recipes", "list_memberships") and not account_allowed(hass, user, account, POLICY_CONTROL):
        raise Unauthorized
    try:
        if action == "lists":
            return [{"id": row.get("id"), "name": plain(row.get("name")), "count": row.get("recipeCount") or 0,
                     "covers": [url for url in row.get("coverPhoto") or []
                                if isinstance(url, str) and url.startswith("https://")][:4]}
                    for row in await client.list_custom_lists() if row.get("id") is not None]
        if action == "list_memberships":
            return {str(tid): ids for tid, ids in (await client.bookmark_memberships()).items()}
        if action == "list_recipes":
            page = msg["page"]
            data = await client.list_recipes_in_list(list_id=msg.get("list_id", 0), page=page, page_size=30)
            items = []
            for row in data.get("bookmarks", data.get("recipes", [])):
                if not isinstance(row, dict):
                    continue
                raw_recipe = row.get("recipe")
                recipe: dict[str, Any] = raw_recipe if isinstance(raw_recipe, dict) else row
                item = _summary(recipe, "favorite")
                item["translation_id"] = row.get("translationId", recipe.get("translationId"))
                item["lists"] = [info.get("listId") for info in row.get("listInfo") or [] if isinstance(info, dict)]
                item["complexity"] = recipe.get("complexity")
                items.append(item)
            return {"items": items, "total": data.get("total", len(items)),
                    "has_more": page < (data.get("totalPage") or 1)}
        if action == "list_create":
            return (await client.create_custom_list(msg.get("name", ""))).get("created_list") or {}
        if action == "list_rename":
            await client.rename_custom_list(msg["list_id"], msg.get("name", ""))
            return {"done": True}
        if action == "list_delete":
            await client.delete_custom_list(msg["list_id"])
            return {"done": True}
        tid = msg.get("translation_id")
        if tid is None and msg.get("recipe_id") is not None:
            # Search results carry the recipe ID; lists need the recipe's translation ID.
            try:
                recipe = await client.get_own_recipe(msg["recipe_id"])
            except McApiError:
                recipe = await client.get_recipe(msg["recipe_id"])
            tid = (recipe or {}).get("translationId")
        if tid is None:
            raise HomeAssistantError(translation_domain=DOMAIN, translation_key="list_write_failed")
        if action == "list_add":
            await client.add_recipes_to_list([int(tid)], list_id=msg.get("list_id", 0))
        else:
            await client.remove_recipes_from_list([int(tid)], list_id=msg.get("list_id", 0))
        return {"done": True, "translation_id": tid}
    except (ValueError, McApiError, aiohttp.ClientError, TimeoutError) as err:
        key = "recipe_list_unavailable" if action in ("lists", "list_recipes", "list_memberships") else "list_write_failed"
        raise HomeAssistantError(translation_domain=DOMAIN, translation_key=key) from err


def register_commands(hass: HomeAssistant) -> None:
    websocket_api.async_register_command(hass, panel_command)
