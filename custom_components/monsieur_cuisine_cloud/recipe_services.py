"""Home Assistant actions for recipes, the shopping list and the planner.

They run the sidebar panel's own commands, so permissions, checks and results stay the same.
This is what an agent (for example over an MCP server) or a script uses instead of the
panel's WebSocket command.
"""
from __future__ import annotations

from types import SimpleNamespace
from typing import Any

import voluptuous as vol
from homeassistant.core import HomeAssistant, ServiceCall, ServiceResponse, SupportsResponse
from homeassistant.helpers import config_validation as cv

from .const import DOMAIN

ATTR_CONFIG_ENTRY_ID = "config_entry_id"
_ACCOUNT = {vol.Optional(ATTR_CONFIG_ENTRY_ID): cv.string}
_RECIPE_ID = vol.All(vol.Coerce(int), vol.Range(min=1))


class _Connection:
    """Stands in for the WebSocket connection the panel commands answer on."""

    def __init__(self, user, context) -> None:
        self.user = user
        self._context = context
        self.result: Any = None

    def context(self, msg):
        return self._context

    def send_result(self, msg_id, result) -> None:
        self.result = result


async def _user(hass: HomeAssistant, call: ServiceCall):
    if call.context.user_id:
        user = await hass.auth.async_get_user(call.context.user_id)
        if user is not None:
            return user
    # Automations and scripts run without a user; Home Assistant trusts them like its other actions.
    return SimpleNamespace(is_admin=True, id=None, permissions=None)


async def _run(hass: HomeAssistant, call: ServiceCall, **msg) -> Any:
    from . import _loaded_account
    from .recipe_panel import PANEL_FIELDS, run_command

    entry, _ = _loaded_account(hass, call.data.get(ATTR_CONFIG_ENTRY_ID))
    data = vol.Schema(PANEL_FIELDS)({"account": entry.entry_id, **msg})
    connection = _Connection(await _user(hass, call), call.context)
    await run_command(hass, connection, {"id": 0, **data})
    return connection.result


async def _search(hass, call):
    return await _run(hass, call, action="search", query=call.data.get("query", ""),
                      include_catalog=call.data["include_catalog"], page=call.data["page"])


async def _get(hass, call):
    if call.data["catalog"]:
        return await _run(hass, call, action="catalog_get", recipe_id=call.data["recipe_id"])
    return await _run(hass, call, action="recipe_get", recipe_id=call.data["recipe_id"])


async def _save(hass, call):
    extra = {"recipe_id": call.data["recipe_id"]} if "recipe_id" in call.data else {}
    action = "recipe_save" if extra else "recipe_create"
    return await _run(hass, call, action=action, recipe=call.data["recipe"], private=call.data["private"],
                      split_amounts=call.data["split_amounts"], **extra)


async def _delete(hass, call):
    return await _run(hass, call, action="recipe_delete", recipe_id=call.data["recipe_id"])


async def _repair(hass, call):
    return await _run(hass, call, action="cover", recipe_id=call.data["recipe_id"])


async def _shopping(hass, call):
    return await _run(hass, call, action="shopping")


async def _add(hass, call):
    extra = {"target": call.data["target"]} if "target" in call.data else {}
    return await _run(hass, call, action="shopping_add", recipe_ids=call.data["recipe_ids"],
                      targets=call.data["targets"], **extra)


async def _clear(hass, call):
    # The panel clears only the list version it showed; read it first.
    current = await _run(hass, call, action="shopping")
    return await _run(hass, call, action="clear", version=current["version"])


async def _planner(hass, call):
    return {"entries": await _run(hass, call, action="planner")}


SERVICES = {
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
    }, SupportsResponse.OPTIONAL),
    "clear_shopping_list": (_clear, {}, SupportsResponse.OPTIONAL),
    "get_weekly_planner": (_planner, {}, SupportsResponse.ONLY),
}


def register(hass: HomeAssistant) -> None:
    for name, (handler, fields, response) in SERVICES.items():
        async def call_handler(call: ServiceCall, handler=handler) -> ServiceResponse:
            return await handler(hass, call)

        hass.services.async_register(DOMAIN, name, call_handler,
                                     schema=vol.Schema({**fields, **_ACCOUNT}), supports_response=response)
