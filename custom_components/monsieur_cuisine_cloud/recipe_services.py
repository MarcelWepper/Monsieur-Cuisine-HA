"""Home Assistant actions for recipes, the shopping list and the planner.

They run the sidebar panel's own commands, so permissions, checks and results stay the same.
This is what an agent (for example over an MCP server) or a script uses instead of the
panel's WebSocket command.
"""
from __future__ import annotations

from collections.abc import Awaitable, Callable
from pathlib import Path
from types import SimpleNamespace
from typing import Any, cast
from urllib.parse import urlparse

import aiohttp
import voluptuous as vol
from homeassistant.core import Context, HomeAssistant, ServiceCall, ServiceResponse, SupportsResponse
from homeassistant.exceptions import HomeAssistantError, ServiceValidationError, Unauthorized
from homeassistant.helpers import config_validation as cv
from homeassistant.helpers.aiohttp_client import async_get_clientsession

from .const import CONF_FIREBASE_TOKEN, CONF_FIREBASE_URL, DOMAIN, SERVICE_SYNC_FIREBASE
from .cover_image import render_cover

MAX_COVER_DOWNLOAD_BYTES = 15 * 1024 * 1024

ATTR_CONFIG_ENTRY_ID = "config_entry_id"
_ACCOUNT = {vol.Optional(ATTR_CONFIG_ENTRY_ID): cv.string}
_RECIPE_ID = vol.All(vol.Coerce(int), vol.Range(min=1))


class _Connection:
    """Stands in for the WebSocket connection the panel commands answer on."""

    def __init__(self, user: Any, context: Context) -> None:
        self.user = user
        self._context = context
        self.result: Any = None

    def context(self, msg: dict[str, Any]) -> Context:
        return self._context

    def send_result(self, msg_id: int, result: Any) -> None:
        self.result = result


async def _user(hass: HomeAssistant, call: ServiceCall) -> Any:
    if call.context.user_id is not None:
        user = await hass.auth.async_get_user(call.context.user_id)
        if user is None or not user.is_active:
            raise Unauthorized(context=call.context)
        return user
    # Automations and scripts run without a user; Home Assistant trusts them like its other actions.
    return SimpleNamespace(is_admin=True, id=None, permissions=None)


async def _run(hass: HomeAssistant, call: ServiceCall, **msg: Any) -> Any:
    from . import _loaded_account
    from .recipe_panel import PANEL_FIELDS, run_command

    entry, _ = _loaded_account(hass, call.data.get(ATTR_CONFIG_ENTRY_ID))
    data = vol.Schema(PANEL_FIELDS)({"account": entry.entry_id, **msg})
    connection = _Connection(await _user(hass, call), call.context)
    await run_command(hass, connection, {"id": 0, **data})
    return connection.result


async def _search(hass: HomeAssistant, call: ServiceCall) -> Any:
    return await _run(hass, call, action="search", query=call.data.get("query", ""),
                      include_catalog=call.data["include_catalog"], page=call.data["page"])


async def _get(hass: HomeAssistant, call: ServiceCall) -> Any:
    if call.data["catalog"]:
        return await _run(hass, call, action="catalog_get", recipe_id=call.data["recipe_id"])
    return await _run(hass, call, action="recipe_get", recipe_id=call.data["recipe_id"])


async def _save(hass: HomeAssistant, call: ServiceCall) -> Any:
    extra = {"recipe_id": call.data["recipe_id"]} if "recipe_id" in call.data else {}
    action = "recipe_save" if extra else "recipe_create"
    return await _run(hass, call, action=action, recipe=call.data["recipe"], private=call.data["private"],
                      split_amounts=call.data["split_amounts"], **extra)


async def _delete(hass: HomeAssistant, call: ServiceCall) -> Any:
    return await _run(hass, call, action="recipe_delete", recipe_id=call.data["recipe_id"])


async def _repair(hass: HomeAssistant, call: ServiceCall) -> Any:
    return await _run(hass, call, action="cover", recipe_id=call.data["recipe_id"])


async def _shopping(hass: HomeAssistant, call: ServiceCall) -> Any:
    return await _run(hass, call, action="shopping")


async def _add(hass: HomeAssistant, call: ServiceCall) -> Any:
    extra = {"target": call.data["target"]} if "target" in call.data else {}
    if "servings" in call.data:
        extra["servings"] = call.data["servings"]
    return await _run(hass, call, action="shopping_add", recipe_ids=call.data["recipe_ids"],
                      targets=call.data["targets"], **extra)


async def _clear(hass: HomeAssistant, call: ServiceCall) -> Any:
    # The panel clears only the list version it showed; read it first.
    current = await _run(hass, call, action="shopping")
    return await _run(hass, call, action="clear", version=current["version"])


async def _planner(hass: HomeAssistant, call: ServiceCall) -> dict[str, Any]:
    return {"entries": await _run(hass, call, action="planner")}


async def _planner_add(hass: HomeAssistant, call: ServiceCall) -> Any:
    return await _run(hass, call, action="planner_add", recipe_id=call.data["recipe_id"],
                      day=call.data["date"].isoformat())


async def _planner_move(hass: HomeAssistant, call: ServiceCall) -> Any:
    return await _run(hass, call, action="planner_move", entry_id=call.data["entry_id"],
                      day=call.data["date"].isoformat())


async def _planner_remove(hass: HomeAssistant, call: ServiceCall) -> Any:
    return await _run(hass, call, action="planner_remove", entry_id=call.data["entry_id"])


async def _pantry_match(hass: HomeAssistant, call: ServiceCall) -> Any:
    return await _run(hass, call, action="pantry_match", have=call.data["ingredients"],
                      max_missing=call.data["max_missing"])


async def _sync_firebase(hass: HomeAssistant, call: ServiceCall) -> dict[str, Any]:
    from . import _loaded_account
    from .firebase_sync import FirebaseAuthError, FirebaseSyncError, sync_with_firebase

    user = await _user(hass, call)
    if not user.is_admin:
        raise Unauthorized
    entry, runtime = _loaded_account(hass, call.data.get(ATTR_CONFIG_ENTRY_ID))
    fb_url = str(entry.options.get(CONF_FIREBASE_URL) or "").strip()
    fb_token = str(entry.options.get(CONF_FIREBASE_TOKEN) or "").strip()
    if not fb_url or not fb_token:
        raise HomeAssistantError(translation_domain=DOMAIN, translation_key="firebase_not_configured")
    try:
        result = await sync_with_firebase(
            runtime["store"],
            async_get_clientsession(hass),
            fb_url,
            fb_token,
            language=getattr(runtime.get("client"), "language", "de-DE"),
        )
    except FirebaseAuthError as err:
        raise HomeAssistantError(translation_domain=DOMAIN, translation_key="firebase_auth_failed") from err
    except (FirebaseSyncError, ValueError) as err:
        raise HomeAssistantError(translation_domain=DOMAIN, translation_key="firebase_sync_failed") from err
    account = runtime.get("account")
    if account is not None:
        await account.async_refresh()
    return result


async def _import_lidl(hass: HomeAssistant, call: ServiceCall) -> dict[str, Any]:
    """Copy the account's own recipes into the IHateCooking household, once."""
    from . import _loaded_account
    from .const import CONF_MODE, MODE_LOCAL
    from .lidl_export import import_own_recipes
    from .mcbridge.client import McApiError

    user = await _user(hass, call)
    if not user.is_admin:
        raise Unauthorized
    entry, runtime = _loaded_account(hass, call.data.get(ATTR_CONFIG_ENTRY_ID))
    if entry.data.get(CONF_MODE) == MODE_LOCAL:
        raise HomeAssistantError(translation_domain=DOMAIN, translation_key="recipe_list_unavailable")
    # Take in what the app changed first, so that nothing newer gets overwritten.
    await _sync_firebase(hass, call)
    try:
        found = await import_own_recipes(runtime["client"], runtime["store"])
    except (McApiError, aiohttp.ClientError, TimeoutError) as err:
        raise HomeAssistantError(translation_domain=DOMAIN, translation_key="recipe_list_unavailable") from err
    # Hand them on to Firebase right away.
    return {**found, "sync": await _sync_firebase(hass, call)}


def _read_local_cover(path: str) -> bytes:
    file_path = Path(path)
    if file_path.stat().st_size > MAX_COVER_DOWNLOAD_BYTES:
        raise ValueError("Cover file exceeds 15 MB")
    return file_path.read_bytes()


async def _download_cover(hass: HomeAssistant, url: str) -> bytes:
    parsed = urlparse(url)
    if parsed.scheme not in ("http", "https") or not parsed.netloc:
        raise HomeAssistantError(translation_domain=DOMAIN, translation_key="cover_download_failed")
    session = async_get_clientsession(hass)
    timeout = aiohttp.ClientTimeout(total=20)
    try:
        async with session.get(url, timeout=timeout) as resp:
            if resp.status != 200:
                raise HomeAssistantError(translation_domain=DOMAIN, translation_key="cover_download_failed")
            chunks = bytearray()
            async for chunk in resp.content.iter_chunked(65536):
                chunks.extend(chunk)
                if len(chunks) > MAX_COVER_DOWNLOAD_BYTES:
                    raise HomeAssistantError(translation_domain=DOMAIN, translation_key="cover_download_failed")
            return bytes(chunks)
    except HomeAssistantError:
        raise
    except (aiohttp.ClientError, TimeoutError, ValueError) as err:
        raise HomeAssistantError(translation_domain=DOMAIN, translation_key="cover_download_failed") from err


async def _set_cover(hass: HomeAssistant, call: ServiceCall) -> dict[str, Any]:
    user = await _user(hass, call)
    if not user.is_admin:
        raise Unauthorized
    image_path = call.data.get("image_path")
    image_url = call.data.get("image_url")
    if bool(image_path) == bool(image_url):
        raise ServiceValidationError(translation_domain=DOMAIN, translation_key="cover_image_invalid")
    if image_path:
        if not hass.config.is_allowed_path(image_path):
            raise HomeAssistantError(translation_domain=DOMAIN, translation_key="cover_path_not_allowed")
        try:
            raw = await hass.async_add_executor_job(_read_local_cover, image_path)
        except (OSError, ValueError) as err:
            raise HomeAssistantError(translation_domain=DOMAIN, translation_key="cover_image_invalid") from err
    else:
        raw = await _download_cover(hass, str(image_url))
    try:
        cover = await hass.async_add_executor_job(render_cover, raw)
    except ValueError as err:
        raise HomeAssistantError(translation_domain=DOMAIN, translation_key="cover_image_invalid") from err
    result = await _run(
        hass, call, action="cover", recipe_id=call.data["recipe_id"],
        private_cover={**cover, "ai_generated": call.data["ai_generated"]},
    )
    return {
        "recipe_id": call.data["recipe_id"],
        "status": (result or {}).get("status"),
        "image": (result or {}).get("image"),
    }


_Handler = Callable[[HomeAssistant, ServiceCall], Awaitable[Any]]
SERVICES: dict[str, tuple[_Handler, dict[Any, Any], SupportsResponse]] = {
    "search_recipes": (_search, {
        vol.Optional("query", default=""): vol.All(cv.string, vol.Length(max=200)),
        vol.Optional("include_catalog", default=False): cv.boolean,
        vol.Optional("page", default=1): vol.All(vol.Coerce(int), vol.Range(min=1)),
    }, SupportsResponse.ONLY),
    "get_recipe": (_get, {
        vol.Required("recipe_id"): _RECIPE_ID,
        vol.Optional("catalog", default=False): cv.boolean,
    }, SupportsResponse.ONLY),
    "save_recipe": (_save, {
        vol.Required("recipe"): dict,
        vol.Optional("recipe_id"): _RECIPE_ID,
        vol.Optional("private", default=False): cv.boolean,
        vol.Optional("split_amounts", default=True): cv.boolean,
    }, SupportsResponse.OPTIONAL),
    "delete_recipe": (_delete, {vol.Required("recipe_id"): _RECIPE_ID}, SupportsResponse.OPTIONAL),
    "repair_recipe": (_repair, {vol.Required("recipe_id"): _RECIPE_ID}, SupportsResponse.OPTIONAL),
    "get_shopping_list": (_shopping, {}, SupportsResponse.ONLY),
    "add_to_shopping_list": (_add, {
        vol.Required("recipe_ids"): vol.All(cv.ensure_list, [_RECIPE_ID], vol.Length(min=1, max=30)),
        vol.Optional("targets", default=["lidl"]): vol.All(cv.ensure_list, [vol.In(("lidl", "local"))],
                                                           vol.Length(min=1, max=2)),
        vol.Optional("target"): cv.entity_id,
        vol.Optional("servings"): vol.All(vol.Coerce(int), vol.Range(min=1, max=99)),
    }, SupportsResponse.OPTIONAL),
    "clear_shopping_list": (_clear, {}, SupportsResponse.OPTIONAL),
    "get_weekly_planner": (_planner, {}, SupportsResponse.ONLY),
    "add_to_weekly_planner": (_planner_add, {
        vol.Required("recipe_id"): _RECIPE_ID,
        vol.Required("date"): cv.date,
    }, SupportsResponse.OPTIONAL),
    "move_in_weekly_planner": (_planner_move, {
        vol.Required("entry_id"): _RECIPE_ID,
        vol.Required("date"): cv.date,
    }, SupportsResponse.OPTIONAL),
    "remove_from_weekly_planner": (_planner_remove, {
        vol.Required("entry_id"): _RECIPE_ID,
    }, SupportsResponse.OPTIONAL),
    "set_recipe_cover": (_set_cover, {
        vol.Required("recipe_id"): _RECIPE_ID,
        vol.Exclusive("image_path", "cover_source"): cv.string,
        vol.Exclusive("image_url", "cover_source"): cv.string,
        vol.Optional("ai_generated", default=True): cv.boolean,
    }, SupportsResponse.OPTIONAL),
    "find_recipes_by_ingredients": (_pantry_match, {
        vol.Required("ingredients"): vol.Any(cv.string, vol.All(cv.ensure_list, [cv.string])),
        vol.Optional("max_missing", default=5): vol.All(vol.Coerce(int), vol.Range(min=0, max=50)),
    }, SupportsResponse.ONLY),
    SERVICE_SYNC_FIREBASE: (_sync_firebase, {}, SupportsResponse.OPTIONAL),
    "import_lidl_recipes": (_import_lidl, {}, SupportsResponse.OPTIONAL),
}


def register(hass: HomeAssistant) -> None:
    for name, (handler, fields, response) in SERVICES.items():
        async def call_handler(call: ServiceCall, handler: _Handler = handler) -> ServiceResponse:
            return cast(ServiceResponse, await handler(hass, call))

        schema = vol.Schema({**fields, **_ACCOUNT})
        hass.services.async_register(
            DOMAIN, name, call_handler,
            schema=schema,  # type: ignore[arg-type]  # HA accepts voluptuous.Schema at runtime; stubs expect probatio.Schema
            supports_response=response,
        )
