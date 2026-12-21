"""Monsieur Cuisine Cloud (unofficial) – Rezepte aus Home Assistant aufs Gerät.

Inoffizielle Integration, keine Verbindung zu Lidl, SilverCrest oder Tecpal.
"""
from __future__ import annotations

from typing import Any, cast

import asyncio
import logging
import time

import aiohttp
import probatio as vol

from homeassistant.auth.permissions.const import POLICY_CONTROL
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import ATTR_DEVICE_ID, Platform
from homeassistant.const import EVENT_STATE_CHANGED
from homeassistant.helpers.event import EventStateChangedData, async_call_later, async_track_state_change_event
from homeassistant.core import Event, HomeAssistant, ServiceCall, ServiceResponse, SupportsResponse, callback
from homeassistant.helpers.typing import ConfigType
from homeassistant.exceptions import HomeAssistantError, ServiceValidationError, Unauthorized
from homeassistant.helpers import config_validation as cv
from homeassistant.helpers import device_registry as dr, entity_registry as er
from homeassistant.helpers.aiohttp_client import async_get_clientsession

from .const import (
    CONF_SHARED_DEVICES,
    CONF_SHOPPING_LIST,
    ATTR_CONFIG_ENTRY_ID,
    ATTR_CONNECT_IF_NEEDED,
    ATTR_DRY_RUN,
    ATTR_PRIVATE,
    ATTR_RECIPE,
    ATTR_RECIPE_ID,
    ATTR_URL,
    CLOUD_LANGUAGES,
    CONF_MODE,
    CONF_REGION,
    LEGACY_REGION,
    MODE_LOCAL,
    CONF_COMPANION_APP_ID,
    CONF_FIREBASE_URL,
    CONF_RELAY_AGENT,
    CONF_RELAY_ENABLED,
    CONF_RELAY_USER,
    CONF_FIREBASE_TOKEN,
    CONF_JWT,
    CONF_SMART_PAIRINGS,
    CONF_USER_ID,
    DATA_ACCOUNT,
    DATA_LIVE,
    DOMAIN,
    EVENT_RECIPE_SENT,
    LIVE_MODEL,
    LIVE_STALE_AFTER,
    SERVICE_ADD_RECIPES_TO_LIST,
    SERVICE_COPY_SHOPPING,
    SERVICE_CREATE_RECIPE_LIST,
    SERVICE_DELETE_RECIPE_LIST,
    SERVICE_LIST_RECIPES_IN_LIST,
    SERVICE_LIST_RECIPE_LISTS,
    SERVICE_OPEN_RECIPE,
    SERVICE_REMOVE_RECIPES_FROM_LIST,
    SERVICE_RENAME_RECIPE_LIST,
    SERVICE_SEND_RECIPE,
)
from .home_devices import async_push_shared_devices
from .migration import CURRENT_VERSION, migrate_data
from .runtime import McConfigEntry, McRuntimeData, loaded_runtimes
from .wake import asleep_watts, wake_if_asleep, wake_switch
from .pairing_issue import remove_pairing_issues, sync_pairing_issues
from .sync_url_issue import remove_sync_url_issue, sync_url_issue
from .coordinator import McAccountCoordinator, McCoordinator, McLiveCoordinator
from .http import ensure_views
from .mcbridge import STATUS_DRAFT, STATUS_PRIVATE, build_payload, from_schema_org
from .mcbridge.cover import default_cover, jpeg_bytes, saved_as_reviewed
from .mcbridge.sources import find_schema_recipe
from .mcbridge.client import JwtAuth, McApiError, McClient

_LOGGER = logging.getLogger(__name__)
PLATFORMS = [Platform.BINARY_SENSOR, Platform.CALENDAR, Platform.SENSOR, Platform.TODO]

# Keine YAML-Konfiguration – Einrichtung nur über die Oberfläche (Config-Entries).
# Macht hassfest zufrieden (async_setup ohne eigenes Schema).
CONFIG_SCHEMA = cv.config_entry_only_config_schema(DOMAIN)


async def async_setup(hass: HomeAssistant, config: ConfigType) -> bool:
    """Einmalige Einrichtung: Empfangs-Adresse und Anmelde-Hilfsseite."""
    hass.data.setdefault(DOMAIN, {})
    ensure_views(hass)
    from .smart_setup import register_pairing_panel
    await register_pairing_panel(hass)
    # Actions are registered once for the integration, not per account; they
    # raise a translated error while no account is loaded.
    _register_services(hass)
    from .recipe_services import register as register_recipe_services
    register_recipe_services(hass)
    return True

SEND_SCHEMA = vol.Schema(
    {
        vol.Exclusive(ATTR_URL, "quelle"): cv.url,
        vol.Exclusive(ATTR_RECIPE, "quelle"): dict[str, Any],
        vol.Optional(ATTR_PRIVATE, default=False): cv.boolean,
        vol.Optional("private_cover"): {vol.Required("details"): str, vol.Required("thumbnail"): str,
                                        vol.Required("ai_generated"): bool},
        vol.Optional(ATTR_RECIPE_ID): vol.Coerce(int),
        vol.Optional(ATTR_CONFIG_ENTRY_ID): cv.string,
        vol.Optional(ATTR_DRY_RUN, default=False): cv.boolean,
    }
)

OPEN_SCHEMA = vol.Schema({
    vol.Required(ATTR_RECIPE_ID): vol.All(vol.Coerce(int), vol.Range(min=1)),
    vol.Optional(ATTR_DEVICE_ID): cv.string,
    vol.Optional(ATTR_CONFIG_ENTRY_ID): cv.string,
    vol.Optional(ATTR_CONNECT_IF_NEEDED, default=False): cv.boolean,
})


COPY_SCHEMA = vol.Schema({
    vol.Required("target"): cv.entity_id,
    vol.Optional(ATTR_CONFIG_ENTRY_ID): cv.string,
    vol.Optional("include_staples", default=False): cv.boolean,
    vol.Optional(ATTR_DRY_RUN, default=False): cv.boolean,
})

AISLE_LABELS = {
    "en": {"produce": "Fruit & vegetables", "meat": "Meat & fish", "dairy": "Dairy & eggs", "bakery": "Bread & bakery",
           "pantry": "Pantry", "other": "Other", "staples": "Probably at home"},
    "de": {"produce": "Obst & Gemüse", "meat": "Fleisch & Fisch", "dairy": "Milchprodukte & Eier", "bakery": "Brot & Backwaren",
           "pantry": "Vorrat", "other": "Sonstiges", "staples": "Vermutlich vorhanden"},
}


async def _copy_shopping(hass: HomeAssistant, call: ServiceCall) -> ServiceResponse:
    """Copy the open shopping lines into another to-do list without duplicating them."""
    from homeassistant.auth.permissions.const import POLICY_READ
    from homeassistant.components.todo import TodoListEntityFeature

    entry, account = _loaded_account(hass, call.data.get(ATTR_CONFIG_ENTRY_ID))
    target = call.data["target"]
    if call.context.user_id:
        from .recipe_panel import account_allowed
        user = await hass.auth.async_get_user(call.context.user_id)
        if user is None:
            raise Unauthorized(context=call.context)
        if not account_allowed(hass, user, entry.entry_id, POLICY_READ) or (
                not user.is_admin and not user.permissions.check_entity(target, POLICY_CONTROL)):
            raise Unauthorized(context=call.context)
    # The integration's own list cannot create items or store descriptions, so the feature check refuses it.
    state = hass.states.get(target)
    if state is None or not target.startswith("todo."):
        raise HomeAssistantError(translation_domain=DOMAIN, translation_key="copy_target_invalid")
    needed = (TodoListEntityFeature.CREATE_TODO_ITEM | TodoListEntityFeature.UPDATE_TODO_ITEM
              | TodoListEntityFeature.SET_DESCRIPTION_ON_ITEM)
    if (state.attributes.get("supported_features", 0) & needed) != needed:
        raise HomeAssistantError(translation_domain=DOMAIN, translation_key="copy_target_unsupported")
    # One copy per target list at a time: two parallel runs would both see an item as missing.
    locks = hass.data.setdefault(f"{DOMAIN}_copy_locks", {})
    async with locks.setdefault(target, asyncio.Lock()):
        return await _copy_shopping_locked(hass, call, entry, account, target)


async def _copy_shopping_locked(hass: HomeAssistant, call: ServiceCall, entry: ConfigEntry,
                                account: McRuntimeData, target: str) -> ServiceResponse:
    from .mcbridge.account import shopping_groups
    from .mcbridge.shopping_copy import plan_copy

    shopping = (account["account"].data or {}).get("shopping")
    if shopping is None:
        raise HomeAssistantError(translation_domain=DOMAIN, translation_key="shopping_unavailable")
    categories, _ = shopping_groups(shopping)
    listing = await hass.services.async_call("todo", "get_items", {"entity_id": target},
                                             blocking=True, return_response=True, context=call.context)
    existing = cast("dict[str, Any]", (listing or {}).get(target) or {}).get("items", [])
    labels = AISLE_LABELS["de" if (hass.config.language or "").startswith("de") else "en"]
    plan = plan_copy(entry.entry_id, categories, existing, labels, call.data["include_staples"])
    if not call.data[ATTR_DRY_RUN]:
        for item in plan.update:
            await hass.services.async_call("todo", "update_item", {
                "entity_id": target, "item": item["uid"], "rename": item["summary"],
                "description": item["description"], "status": "needs_action"}, blocking=True, context=call.context)
        for item in plan.add:
            await hass.services.async_call("todo", "add_item", {
                "entity_id": target, "item": item["summary"], "description": item["description"]}, blocking=True,
                context=call.context)
    return {"added": len(plan.add), "updated": len(plan.update), "unchanged": plan.unchanged,
            "skipped_staples": plan.skipped_staples, "problems": plan.problems, "dry_run": call.data[ATTR_DRY_RUN]}


MAX_RECIPE_LINES = 300


def _check_recipe_size(data: Any) -> None:
    """Cap ingredient and step counts of foreign recipe data before converting it."""
    if not isinstance(data, dict):
        return
    for field in ("recipeIngredient", "recipeInstructions"):
        value = data.get(field)
        if isinstance(value, list) and len(value) > MAX_RECIPE_LINES:
            raise HomeAssistantError(translation_domain=DOMAIN, translation_key="recipe_page_too_large")


async def async_migrate_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Config-Eintrag auf das aktuelle Format heben.

    HA ruft das bei jedem Versionssprung des Eintrags auf – entscheidend fürs
    Update: Ein neuer Code darf das gespeicherte Format ändern, ohne dass sich
    der Nutzer neu anmelden muss. Die Anmeldung (Tokens) bleibt erhalten; nur
    die Felder ziehen um (siehe ``migration.migrate_data``).
    """
    _LOGGER.debug("MC-Migration: Eintrag Version %s", entry.version)
    if entry.version > CURRENT_VERSION:
        # Neuerer Eintrag als dieser Code (Herabstufung) – nicht migrierbar.
        _LOGGER.warning(
            "MC-Migration: Eintrag Version %s ist neuer als unterstützt (%s)",
            entry.version, CURRENT_VERSION,
        )
        return False
    if entry.version < CURRENT_VERSION:
        neu = migrate_data(entry.version, dict(entry.data))
        hass.config_entries.async_update_entry(entry, data=neu, version=CURRENT_VERSION)
        _LOGGER.info("MC-Migration: Eintrag auf Version %s gehoben", CURRENT_VERSION)
    return True


DEVICE_PUSH_DELAY_S = 10


def _start_device_share(hass: HomeAssistant, entry: McConfigEntry) -> None:
    """A ticked device that changes reaches IHateCooking within seconds, not at the next poll."""
    pending: dict[str, Any] = {}

    async def _push(_now: Any) -> None:
        pending.pop("cancel", None)
        await async_push_shared_devices(hass, entry)

    @callback
    def _changed(event: Event[EventStateChangedData]) -> None:
        if event.data.get("entity_id") not in (entry.options.get(CONF_SHARED_DEVICES) or []):
            return
        if cancel := pending.pop("cancel", None):
            cancel()
        pending["cancel"] = async_call_later(hass, DEVICE_PUSH_DELAY_S, _push)

    def _stop() -> None:
        if cancel := pending.pop("cancel", None):
            cancel()

    entry.async_on_unload(hass.bus.async_listen(EVENT_STATE_CHANGED, _changed))
    entry.async_on_unload(_stop)


def _start_firebase_sync(hass: HomeAssistant, entry: McConfigEntry, account: McAccountCoordinator) -> None:
    """The first account refresh runs before runtime_data holds the store, so sync once it does."""
    _start_device_share(hass, entry)
    if not entry.options.get(CONF_FIREBASE_TOKEN):
        return
    entry.async_create_task(hass, account.async_refresh(), "mc-firebase-initial-sync")
    if target := entry.options.get(CONF_SHOPPING_LIST):
        # A change on the shared list goes on to the app without waiting for the next poll.
        async def _changed(event: Event[EventStateChangedData]) -> None:
            await account.async_request_refresh()

        entry.async_on_unload(async_track_state_change_event(hass, [target], _changed))


async def _setup_chat_relay(hass: HomeAssistant, entry: McConfigEntry) -> None:
    """Keep one poller per loaded entry and reconcile it on options changes."""
    lock = asyncio.Lock()
    task: asyncio.Task[None] | None = None
    active_options = None
    unloading = False

    async def reconcile(hass: HomeAssistant, entry: McConfigEntry) -> None:
        nonlocal task, active_options
        async with lock:
            while not unloading:
                options = entry.options
                configured = tuple(options.get(key) for key in (
                    CONF_FIREBASE_URL, CONF_FIREBASE_TOKEN, CONF_RELAY_AGENT, CONF_RELAY_USER,
                ))
                desired = configured if options.get(CONF_RELAY_ENABLED) is True and all(configured) else None
                if task is not None and not task.done():
                    if desired == active_options:
                        return
                    task.cancel()
                    await asyncio.wait((task,))
                    # Options may have changed again while the old poller stopped.
                    continue
                if desired is not None:
                    from .chat_relay import run_chat_relay

                    task = entry.async_create_background_task(
                        hass, run_chat_relay(hass, entry), "mc-firebase-chat-relay",
                    )
                    active_options = desired
                return

    def stop() -> None:
        nonlocal unloading
        unloading = True
        if task is not None:
            task.cancel()

    entry.async_on_unload(stop)
    entry.async_on_unload(entry.add_update_listener(reconcile))
    await reconcile(hass, entry)


async def async_setup_entry(hass: HomeAssistant, entry: McConfigEntry) -> bool:
    from .kitchen_store import KitchenStore, LocalMcClient

    store = KitchenStore(hass, entry.entry_id)
    local_only = entry.data.get(CONF_MODE) == MODE_LOCAL or not entry.data.get(CONF_JWT)
    if local_only:
        lang = "en-US" if (hass.config.language or "").startswith("en") else "de-DE"
        client: Any = LocalMcClient(store, language=lang)
        coordinator = McCoordinator(hass, entry, client)
        await coordinator.async_config_entry_first_refresh()
        account = McAccountCoordinator(hass, entry, client)
        await account.async_refresh()
        entry.runtime_data = {
            "client": client, "store": store, "coordinator": coordinator, "account": account,
        }
        _start_firebase_sync(hass, entry, account)
        await _setup_chat_relay(hass, entry)
        await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
        from .llm_api import remove_api, sync_api
        sync_api(hass, entry)
        entry.async_on_unload(entry.add_update_listener(_entry_updated))
        entry.async_on_unload(lambda: remove_api(hass, entry.entry_id))
        return True

    session = async_get_clientsession(hass)

    def _save_jwt(jwt: str) -> None:
        # Der JWT wird ~stündlich erneuert → neuen Wert sofort speichern
        hass.config_entries.async_update_entry(entry, data={**entry.data, CONF_JWT: jwt})

    auth = JwtAuth(
        session,
        entry.data[CONF_JWT],
        entry.data[CONF_COMPANION_APP_ID],
        on_refresh=_save_jwt,
        user_id=entry.data.get(CONF_USER_ID),
    )
    client = McClient(session, auth, language=CLOUD_LANGUAGES[entry.data.get(CONF_REGION, LEGACY_REGION)])
    coordinator = McCoordinator(hass, entry, client)
    await coordinator.async_config_entry_first_refresh()

    # Repair notice while a Smart is unpaired; checked again on every account poll.
    def _check_pairing() -> None:
        sync_pairing_issues(hass, entry, (coordinator.data or {}).get("devices"))
        sync_url_issue(hass, entry)

    _check_pairing()
    entry.async_on_unload(coordinator.async_add_listener(_check_pairing))

    # Konto-Daten (Einkaufsliste, Wochenplaner). Dürfen die Einrichtung nicht
    # aufhalten: ein Fehler lässt nur todo/calendar vorerst leer, der Rest läuft.
    account = McAccountCoordinator(hass, entry, client)
    await account.async_refresh()

    # Live-Status (Push über gRPC). Läuft neben dem regelmäßigen Abruf und
    # darf die Einrichtung nicht aufhalten: schlägt der Strom fehl, bleiben nur
    # die Live-Entitäten unbestimmt.
    live = McLiveCoordinator(hass, entry, auth, client)
    live.async_start()

    entry.runtime_data = {
        "client": client, "store": store, "coordinator": coordinator,
        "account": account, "live": live,
    }
    _start_firebase_sync(hass, entry, account)
    await _setup_chat_relay(hass, entry)
    try:
        await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    except Exception:
        # Do not leave the live stream running for an entry that failed to set up.
        try:
            await live.async_stop()
        except Exception:  # keep the original setup error
            _LOGGER.exception("Stopping the live connection after a failed setup failed")
        raise
    # Recipe tools for AI assistants (option, on by default; an agent still has to pick them).
    from .llm_api import remove_api, sync_api
    sync_api(hass, entry)
    entry.async_on_unload(entry.add_update_listener(_entry_updated))
    entry.async_on_unload(lambda: remove_api(hass, entry.entry_id))
    # Appliances that left the account leave Home Assistant too.
    @callback
    def drop_stale_devices() -> None:
        ids = set((coordinator.data or {}).get("devices") or {})
        if not coordinator.last_update_success or not ids:
            return  # a failed or empty answer is no proof that the appliances are gone
        registry = dr.async_get(hass)
        for device in dr.async_entries_for_config_entry(registry, entry.entry_id):
            mine = {identifier for domain, identifier in device.identifiers if domain == DOMAIN}
            if mine and not mine & ids:
                registry.async_update_device(device.id, remove_config_entry_id=entry.entry_id)

    entry.async_on_unload(coordinator.async_add_listener(drop_stale_devices))
    drop_stale_devices()
    # A "Kochen" page in the sidebar while a Smart is cooking.
    from .cooking_panel import setup as setup_cooking_panel
    entry.async_on_unload(setup_cooking_panel(hass))
    return True


async def _entry_updated(hass: HomeAssistant, entry: McConfigEntry) -> None:
    from .llm_api import sync_api
    sync_api(hass, entry)
    # Unticking a device must delete it in the cloud right away, not at the next poll.
    await async_push_shared_devices(hass, entry)


async def async_remove_entry(hass: HomeAssistant, entry: McConfigEntry) -> None:
    """Removing the account also removes its pairing notices."""
    remove_pairing_issues(hass, entry)
    remove_sync_url_issue(hass, entry)


async def async_unload_entry(hass: HomeAssistant, entry: McConfigEntry) -> bool:
    ok = await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
    if ok:
        if live := entry.runtime_data.get("live"):
            await live.async_stop()
    return ok


def _loaded_account(hass: HomeAssistant, requested_id: str | None) -> tuple[ConfigEntry, McRuntimeData]:
    runtime = loaded_runtimes(hass)
    entries = [entry for entry in hass.config_entries.async_entries(DOMAIN)
               if entry.entry_id in runtime and requested_id in (None, entry.entry_id)]
    if not entries:
        raise ServiceValidationError(translation_domain=DOMAIN, translation_key="account_not_loaded")
    if len(entries) > 1:
        raise ServiceValidationError(translation_domain=DOMAIN, translation_key="select_account")
    return entries[0], runtime[entries[0].entry_id]


async def _open_recipe(hass: HomeAssistant, call: ServiceCall) -> ServiceResponse:
    entry, account = _loaded_account(hass, call.data.get(ATTR_CONFIG_ENTRY_ID))
    devices = account["coordinator"].data["devices"]
    eligible = [did for did, device in devices.items() if device.get("modelName") == LIVE_MODEL]
    selected = call.data.get(ATTR_DEVICE_ID)
    if selected is not None:
        device_entry = dr.async_get(hass).async_get(selected)
        eligible = [did for did in eligible if device_entry is not None
                    and (DOMAIN, did) in device_entry.identifiers]
    if len(eligible) != 1:
        raise HomeAssistantError(translation_domain=DOMAIN, translation_key="select_smart")
    device_id = eligible[0]
    if call.context.user_id is not None:
        user = await hass.auth.async_get_user(call.context.user_id)
        if user is None or not user.is_active:
            raise Unauthorized(context=call.context)
        if not user.is_admin:
            device_entry = dr.async_get(hass).async_get_device_by_identifier((DOMAIN, device_id), entry.entry_id)
            if not device_entry or not any(
                item.config_entry_id == entry.entry_id and user.permissions.check_entity(item.entity_id, POLICY_CONTROL)
                for item in er.async_entries_for_device(er.async_get(hass), device_entry.id)
            ):
                raise Unauthorized(context=call.context)
    pairing = entry.data.get(CONF_SMART_PAIRINGS, {}).get(device_id, {})
    if not pairing.get("token") or pairing.get("companion_id") != entry.data[CONF_COMPANION_APP_ID]:
        raise HomeAssistantError(translation_domain=DOMAIN, translation_key="pair_first")

    client = account["client"]
    rid = call.data[ATTR_RECIPE_ID]
    # One plug per account: with several Smarts it would be unclear which one it powers.
    plug = wake_switch(entry) if sum(d.get("modelName") == LIVE_MODEL for d in devices.values()) == 1 else None
    kitchen = plug and er.async_get(hass).async_get_entity_id("sensor", DOMAIN, f"{device_id}_kitchen_status")
    try:
        recipe = await client.get_recipe_for_display(rid)
        title = recipe.get("name") or recipe.get("title")
        if str(recipe.get("id")) != str(rid) or not isinstance(title, str) or not title.strip():
            raise ValueError
    except (McApiError, aiohttp.ClientError, TimeoutError, ValueError, KeyError, AttributeError):
        raise HomeAssistantError(translation_domain=DOMAIN, translation_key="catalogue_unavailable") from None
    if call.context.user_id and recipe.get("status") == STATUS_PRIVATE:
        from homeassistant.auth.permissions.const import POLICY_READ
        from .recipe_panel import account_allowed
        if not account_allowed(hass, user, entry.entry_id, POLICY_READ):
            raise Unauthorized(context=call.context)
    requests = account["live"].recipe_requests

    def check_pairing() -> None:
        if (loaded_runtimes(hass).get(entry.entry_id) is not account
                or entry.data.get(CONF_SMART_PAIRINGS, {}).get(device_id) != pairing):
            raise HomeAssistantError(translation_domain=DOMAIN, translation_key="pair_first")

    check_pairing()
    try:
        connection = await requests.ensure_connected(
            device_id, allow_switch=call.data[ATTR_CONNECT_IF_NEEDED],
            fresh_since=time.time() - LIVE_STALE_AFTER.total_seconds(),
            connect=lambda: client.connect_smart(device_id, pairing["token"]),
            wake=(lambda: wake_if_asleep(
                hass, plug, kitchen, asleep_watts(entry), context=call.context
            )) if plug else None,
        )
    except McApiError as err:
        _LOGGER.warning("The Smart connection request was declined: %s, %s", _service_reason(err), err.message)
        raise HomeAssistantError(translation_domain=DOMAIN, translation_key="connect_rejected",
                                 translation_placeholders={"reason": _service_reason(err)}) from None
    except (aiohttp.ClientError, TimeoutError, ValueError, UnicodeError):
        raise HomeAssistantError(translation_domain=DOMAIN, translation_key="connection_unconfirmed") from None
    if connection != "connected":
        raise HomeAssistantError(translation_domain=DOMAIN, translation_key=connection)
    check_pairing()
    try:
        request = requests.begin(device_id, rid, title)
    except ValueError:
        raise HomeAssistantError(translation_domain=DOMAIN, translation_key="await_existing") from None
    try:
        await client.open_recipe(device_id, pairing["token"], rid, title)
    except McApiError as err:
        requests.update(device_id, "request_failed", request)
        _LOGGER.warning("The Smart recipe request was declined: %s, %s", _service_reason(err), err.message)
        raise HomeAssistantError(translation_domain=DOMAIN, translation_key="open_rejected",
                                 translation_placeholders={"reason": _service_reason(err)}) from None
    except (aiohttp.ClientError, TimeoutError, ValueError, UnicodeError):
        requests.update(device_id, "delivery_unknown", request)
        raise HomeAssistantError(translation_domain=DOMAIN, translation_key="delivery_unknown") from None
    response: dict[str, Any] = {"recipe_id": rid, "title": title, "status": request.status, "started": request.started}
    if call.data[ATTR_CONNECT_IF_NEEDED]:
        response["connection"] = "confirmed"
    return response



def _recipe_summary(row: dict[str, Any]) -> dict[str, Any]:
    """One bookmark row reduced to what an action caller needs (the cloud sends the whole recipe)."""
    nested = row.get("recipe")
    recipe: dict[str, Any] = nested if isinstance(nested, dict) else {}
    picture = recipe.get("thumbnail")
    thumb: dict[str, Any] = picture if isinstance(picture, dict) else {}
    return {
        "translation_id": row.get("translationId", recipe.get("translationId")),
        "recipe_id": recipe.get("id"),
        "name": recipe.get("name"),
        "duration_min": recipe.get("duration"),
        "preparation_min": recipe.get("preparationDuration"),
        "complexity": recipe.get("complexity"),
        "rating": recipe.get("rating"),
        "url": recipe.get("url"),
        "image": thumb.get("landscape"),
        "lists": [info.get("name") for info in row.get("listInfo") or [] if isinstance(info, dict)],
        "added": row.get("lastUpdated"),
    }

def _service_reason(err: McApiError) -> str:
    reason = f"HTTP {err.status}"
    if type(err.code) is int:
        reason += f", code {err.code}"
    return reason


def _register_services(hass: HomeAssistant) -> None:
    if not hass.services.has_service(DOMAIN, SERVICE_OPEN_RECIPE):
        async def open_recipe(call: ServiceCall) -> ServiceResponse:
            return await _open_recipe(hass, call)

        hass.services.async_register(DOMAIN, SERVICE_OPEN_RECIPE, open_recipe, schema=OPEN_SCHEMA,
                                     supports_response=SupportsResponse.OPTIONAL)

    if not hass.services.has_service(DOMAIN, SERVICE_COPY_SHOPPING):
        async def copy_shopping(call: ServiceCall) -> ServiceResponse:
            return await _copy_shopping(hass, call)

        hass.services.async_register(DOMAIN, SERVICE_COPY_SHOPPING, copy_shopping, schema=COPY_SCHEMA,
                                     supports_response=SupportsResponse.OPTIONAL)

    if hass.services.has_service(DOMAIN, SERVICE_SEND_RECIPE):
        return

    async def send_recipe(call: ServiceCall) -> ServiceResponse:
        entry, account = _loaded_account(hass, call.data.get(ATTR_CONFIG_ENTRY_ID))
        if call.context.user_id:
            from .recipe_panel import account_allowed
            from homeassistant.auth.permissions.const import POLICY_READ
            user = await hass.auth.async_get_user(call.context.user_id)
            local_preview = call.data[ATTR_DRY_RUN] and not call.data.get(ATTR_URL)
            policy = POLICY_READ if local_preview else POLICY_CONTROL
            if not account_allowed(hass, user, entry.entry_id, policy):
                raise Unauthorized(context=call.context)
        client: McClient = account["client"]

        if url := call.data.get(ATTR_URL):
            from .recipe_fetch import fetch_recipe_page
            html = await fetch_recipe_page(hass, url)
            data = await hass.async_add_executor_job(find_schema_recipe, html)
            if data is None:
                raise HomeAssistantError(translation_domain=DOMAIN, translation_key="no_schema_recipe")
        else:
            data = call.data.get(ATTR_RECIPE)
        if not data:
            raise ServiceValidationError(translation_domain=DOMAIN, translation_key="url_or_recipe")

        _check_recipe_size(data)
        try:
            recipe = from_schema_org(data, language=client.language)
        except (ValueError, TypeError, KeyError, AttributeError, RecursionError) as err:
            raise HomeAssistantError(translation_domain=DOMAIN, translation_key="recipe_data_invalid") from err
        response: dict[str, Any] = {
            "title": recipe.title,
            "steps": [
                {"title": s.title, "setting": s.setting.describe(recipe.language) if s.setting else None}
                for s in recipe.steps
            ],
            "warnings": recipe.warnings,
        }
        if call.data[ATTR_DRY_RUN]:
            response["preview"] = recipe.preview()
            if url:
                response["recipe"] = data
            return response

        try:
            cover = call.data.get("private_cover")
            if cover or call.data[ATTR_PRIVATE]:
                if call.data.get(ATTR_RECIPE_ID) or not recipe.steps or not any(g.ingredients for g in recipe.groups):
                    raise ServiceValidationError(translation_domain=DOMAIN, translation_key="private_needs_new_recipe")
                if recipe.preparation_min < 1 or recipe.ready_in_min < 1:
                    # The manufacturer refuses a private recipe without both times. Stop before uploading images.
                    raise HomeAssistantError(translation_domain=DOMAIN, translation_key="recipe_times_required")
                payload = build_payload(recipe, status=STATUS_PRIVATE)
                if cover:
                    images = {key: jpeg_bytes(cover[key]) for key in ("details", "thumbnail")}
                    ai_generated = cover["ai_generated"]
                else:
                    images = await hass.async_add_executor_job(default_cover)
                    ai_generated = False
                for role, field in (("details", "detailsImage"), ("thumbnail", "thumbnail")):
                    media_id = await client.upload_cover(images[role], role)
                    payload[field] = {"landscapeMediaId": media_id, "portraitMediaId": None,
                                      "portraitIsAiGenerated": ai_generated,
                                      "landscapeIsAiGenerated": ai_generated}
                result = await client.create_recipe(payload)
                stored = await client.get_own_recipe(result["id"])
                if stored.get("status") != STATUS_PRIVATE:
                    # The service keeps a new recipe as a draft. Its own editor then saves
                    # the same recipe once more as private (observed on 30 November 2026).
                    final = build_payload(recipe, status=STATUS_PRIVATE, existing=stored)
                    final.update({field: payload[field] for field in ("detailsImage", "thumbnail")})
                    await client.update_recipe(result["id"], final)
                    stored = await client.get_own_recipe(result["id"])
                if not saved_as_reviewed(stored, payload):
                    raise HomeAssistantError(translation_domain=DOMAIN, translation_key="private_unverified")
                result = stored
            elif rid := call.data.get(ATTR_RECIPE_ID):
                existing = await client.get_own_recipe(rid)
                result = await client.update_recipe(rid, build_payload(recipe, existing=existing))
            else:
                result = await client.create_recipe(build_payload(recipe, status=STATUS_DRAFT))
        except McApiError as err:
            raise HomeAssistantError(translation_domain=DOMAIN, translation_key="cloud_refused",
                                     translation_placeholders={"reason": _service_reason(err)}) from err
        except (ValueError, aiohttp.ClientError, TimeoutError) as err:
            # A cover that is no valid JPEG or a lost upload: say so instead of a raw traceback.
            raise HomeAssistantError(translation_domain=DOMAIN, translation_key="recipe_save_failed") from err

        response.update(recipe_id=result.get("id"), status=result.get("status"))
        if (store := account.get("store")) is not None and result.get("id") is not None:
            from .lidl_export import remember
            try:
                await remember(store, await client.get_own_recipe(result["id"]))
            except (McApiError, aiohttp.ClientError, TimeoutError, KeyError, TypeError, ValueError) as err:
                _LOGGER.warning("MC export: saved recipe not passed on to IHateCooking: %s", err)
        hass.bus.async_fire(EVENT_RECIPE_SENT, {"recipe_id": result.get("id"), "title": recipe.title})
        await account["coordinator"].async_request_refresh()
        return response

    hass.services.async_register(DOMAIN, SERVICE_SEND_RECIPE, send_recipe, schema=SEND_SCHEMA,
                                 supports_response=SupportsResponse.OPTIONAL)

    async def _resolve_translation_ids(client: McClient, call: ServiceCall) -> list[int]:
        tids = [int(i) for i in (call.data.get("translation_ids") or [])]
        for rid in (call.data.get("recipe_ids") or []):
            recipe_data = None
            try:
                recipe_data = await client.get_own_recipe(int(rid))
            except McApiError:
                recipe_data = await client.get_recipe(int(rid))
            tid = (recipe_data or {}).get("translationId") if isinstance(recipe_data, dict) else None
            if tid is None:
                raise ServiceValidationError(
                    translation_domain=DOMAIN,
                    translation_key="cloud_refused",
                    translation_placeholders={"reason": f"Recipe {rid} has no translationId"},
                )
            tids.append(int(tid))
        if not tids:
            raise ServiceValidationError(
                translation_domain=DOMAIN,
                translation_key="cloud_refused",
                translation_placeholders={"reason": "Provide translation_ids or recipe_ids"},
            )
        return list(dict.fromkeys(tids))

    async def list_recipe_lists(call: ServiceCall) -> dict[str, Any]:
        _, account = _loaded_account(hass, call.data.get(ATTR_CONFIG_ENTRY_ID))
        try:
            lists = await account["client"].list_custom_lists()
        except McApiError as err:
            raise HomeAssistantError(translation_domain=DOMAIN, translation_key="cloud_refused",
                                     translation_placeholders={"reason": _service_reason(err)}) from err
        return {"lists": lists}

    async def create_recipe_list(call: ServiceCall) -> dict[str, Any]:
        _, account = _loaded_account(hass, call.data.get(ATTR_CONFIG_ENTRY_ID))
        try:
            created: dict[str, Any] = await account["client"].create_custom_list(call.data["name"])
            return created
        except ValueError as err:
            raise ServiceValidationError(translation_domain=DOMAIN, translation_key="cloud_refused",
                                         translation_placeholders={"reason": str(err)}) from err
        except McApiError as err:
            raise HomeAssistantError(translation_domain=DOMAIN, translation_key="cloud_refused",
                                     translation_placeholders={"reason": _service_reason(err)}) from err

    async def rename_recipe_list(call: ServiceCall) -> dict[str, Any]:
        _, account = _loaded_account(hass, call.data.get(ATTR_CONFIG_ENTRY_ID))
        try:
            lists = await account["client"].rename_custom_list(call.data["list_id"], call.data["name"])
        except ValueError as err:
            raise ServiceValidationError(translation_domain=DOMAIN, translation_key="cloud_refused",
                                         translation_placeholders={"reason": str(err)}) from err
        except McApiError as err:
            raise HomeAssistantError(translation_domain=DOMAIN, translation_key="cloud_refused",
                                     translation_placeholders={"reason": _service_reason(err)}) from err
        return {"lists": lists}

    async def delete_recipe_list(call: ServiceCall) -> dict[str, Any]:
        _, account = _loaded_account(hass, call.data.get(ATTR_CONFIG_ENTRY_ID))
        try:
            lists = await account["client"].delete_custom_list(call.data["list_id"])
        except ValueError as err:
            raise ServiceValidationError(translation_domain=DOMAIN, translation_key="cloud_refused",
                                         translation_placeholders={"reason": str(err)}) from err
        except McApiError as err:
            raise HomeAssistantError(translation_domain=DOMAIN, translation_key="cloud_refused",
                                     translation_placeholders={"reason": _service_reason(err)}) from err
        return {"lists": lists}

    async def list_recipes_in_list(call: ServiceCall) -> dict[str, Any]:
        _, account = _loaded_account(hass, call.data.get(ATTR_CONFIG_ENTRY_ID))
        list_id = call.data["list_id"]
        try:
            data = await account["client"].list_recipes_in_list(
                list_id=list_id, page=call.data["page"], page_size=call.data["page_size"],
            )
        except ValueError as err:
            raise ServiceValidationError(translation_domain=DOMAIN, translation_key="cloud_refused",
                                         translation_placeholders={"reason": str(err)}) from err
        except McApiError as err:
            raise HomeAssistantError(translation_domain=DOMAIN, translation_key="cloud_refused",
                                     translation_placeholders={"reason": _service_reason(err)}) from err
        return {
            "list_id": list_id,
            "page": data.get("currentPage", call.data["page"]),
            "total_pages": data.get("totalPage", 1),
            "total": data.get("total", 0),
            "recipes": [_recipe_summary(row) for row in data.get("bookmarks", data.get("recipes", []))
                        if isinstance(row, dict)],
        }

    async def add_recipes_to_list(call: ServiceCall) -> dict[str, Any]:
        _, account = _loaded_account(hass, call.data.get(ATTR_CONFIG_ENTRY_ID))
        client = account["client"]
        list_id = call.data["list_id"]
        try:
            tids = await _resolve_translation_ids(client, call)
            await client.add_recipes_to_list(tids, list_id=list_id)
        except ValueError as err:
            raise ServiceValidationError(translation_domain=DOMAIN, translation_key="cloud_refused",
                                         translation_placeholders={"reason": str(err)}) from err
        except McApiError as err:
            raise HomeAssistantError(translation_domain=DOMAIN, translation_key="cloud_refused",
                                     translation_placeholders={"reason": _service_reason(err)}) from err
        return {"list_id": list_id, "translation_ids": tids}

    async def remove_recipes_from_list(call: ServiceCall) -> dict[str, Any]:
        _, account = _loaded_account(hass, call.data.get(ATTR_CONFIG_ENTRY_ID))
        client = account["client"]
        list_id = call.data["list_id"]
        try:
            tids = await _resolve_translation_ids(client, call)
            await client.remove_recipes_from_list(tids, list_id=list_id)
        except ValueError as err:
            raise ServiceValidationError(translation_domain=DOMAIN, translation_key="cloud_refused",
                                         translation_placeholders={"reason": str(err)}) from err
        except McApiError as err:
            raise HomeAssistantError(translation_domain=DOMAIN, translation_key="cloud_refused",
                                     translation_placeholders={"reason": _service_reason(err)}) from err
        return {"list_id": list_id, "translation_ids": tids}

    hass.services.async_register(
        DOMAIN, SERVICE_LIST_RECIPE_LISTS, list_recipe_lists,
        schema=vol.Schema({vol.Optional(ATTR_CONFIG_ENTRY_ID): cv.string}),
        supports_response=SupportsResponse.ONLY,
    )
    hass.services.async_register(
        DOMAIN, SERVICE_CREATE_RECIPE_LIST, create_recipe_list,
        schema=vol.Schema({vol.Required("name"): cv.string, vol.Optional(ATTR_CONFIG_ENTRY_ID): cv.string}),
        supports_response=SupportsResponse.OPTIONAL,
    )
    hass.services.async_register(
        DOMAIN, SERVICE_RENAME_RECIPE_LIST, rename_recipe_list,
        schema=vol.Schema({
            vol.Required("list_id"): vol.Coerce(int),
            vol.Required("name"): cv.string,
            vol.Optional(ATTR_CONFIG_ENTRY_ID): cv.string,
        }),
        supports_response=SupportsResponse.OPTIONAL,
    )
    hass.services.async_register(
        DOMAIN, SERVICE_DELETE_RECIPE_LIST, delete_recipe_list,
        schema=vol.Schema({
            vol.Required("list_id"): vol.Coerce(int),
            vol.Optional(ATTR_CONFIG_ENTRY_ID): cv.string,
        }),
        supports_response=SupportsResponse.OPTIONAL,
    )
    hass.services.async_register(
        DOMAIN, SERVICE_LIST_RECIPES_IN_LIST, list_recipes_in_list,
        schema=vol.Schema({
            vol.Optional("list_id", default=0): vol.Coerce(int),
            vol.Optional("page", default=1): vol.All(vol.Coerce(int), vol.Range(min=1)),
            vol.Optional("page_size", default=12): vol.All(vol.Coerce(int), vol.Range(min=1, max=50)),
            vol.Optional(ATTR_CONFIG_ENTRY_ID): cv.string,
        }),
        supports_response=SupportsResponse.ONLY,
    )
    _list_recipes_mutation_schema = vol.Schema({
        vol.Optional("list_id", default=0): vol.Coerce(int),
        vol.Optional("translation_ids"): vol.All(cv.ensure_list, [vol.Coerce(int)]),
        vol.Optional("recipe_ids"): vol.All(cv.ensure_list, [vol.Coerce(int)]),
        vol.Optional(ATTR_CONFIG_ENTRY_ID): cv.string,
    })
    hass.services.async_register(
        DOMAIN, SERVICE_ADD_RECIPES_TO_LIST, add_recipes_to_list,
        schema=_list_recipes_mutation_schema,
        supports_response=SupportsResponse.OPTIONAL,
    )
    hass.services.async_register(
        DOMAIN, SERVICE_REMOVE_RECIPES_FROM_LIST, remove_recipes_from_list,
        schema=_list_recipes_mutation_schema,
        supports_response=SupportsResponse.OPTIONAL,
    )
