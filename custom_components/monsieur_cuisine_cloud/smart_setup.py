"""Configure a physically paired Smart in Home Assistant's administrator UI."""
import inspect
from pathlib import Path
from typing import Any

import aiohttp
import probatio as vol
from homeassistant.config_entries import ConfigEntry, ConfigFlowResult, OptionsFlow
from homeassistant.core import HomeAssistant
from homeassistant.data_entry_flow import section
from homeassistant.helpers import selector
from homeassistant.helpers.aiohttp_client import async_get_clientsession

from .const import (AI_ACCESS_LEVELS, CONF_AI_ACCESS, CONF_AI_INSTRUCTIONS, CONF_AI_TOOLS, CONF_CHAT_AGENT, CONF_COMPANION_APP_ID,
                    CONF_FIREBASE_TOKEN, CONF_FIREBASE_URL, CONF_RELAY_AGENT, CONF_RELAY_ENABLED, CONF_RELAY_USER, CONF_LIST_STYLE, CONF_MODE, CONF_SHOPPING_LIST, CONF_SKIP_STAPLES,
                    CONF_SHARED_DEVICES, CONF_SMART_PAIRINGS, CONF_SWITCHABLE_DEVICES, CONF_SYNC_MODE, CONF_WAKE_SWITCH, DOMAIN, LIST_STYLES, MODE_LOCAL, PAIR_PANEL,
                    PAIR_QR_FIELD, SYNC_MODE_LIDL_PRIMARY, SYNC_MODE_LOCAL_ONLY, SYNC_MODE_LOCAL_PRIMARY, SYNC_MODES)
from .mcbridge.client import McApiError
from .runtime import loaded_runtimes
from .mcbridge.smart import read_pairing_qr
from .wake import wake_options, wake_problem, wake_schema


async def register_pairing_panel(hass: HomeAssistant) -> None:
    """Serve the camera reader locally. Its submit uses HA's authenticated options API."""
    from .connect import register_connect_command
    register_connect_command(hass)
    if "frontend" not in hass.config.components:
        return
    from homeassistant.components.panel_custom import async_register_panel

    from homeassistant.loader import async_get_integration
    # The version is part of the path, so browsers load new panel files (and their imports) after an update.
    version = (await async_get_integration(hass, DOMAIN)).version
    url = f"/monsieur-cuisine-cloud-assets/{version}"
    hass.data.setdefault(DOMAIN, {})["assets_url"] = url
    static_dir = str(Path(__file__).with_name("www"))
    if hasattr(hass.http, "async_register_static_paths"):
        from homeassistant.components.http import StaticPathConfig
        await hass.http.async_register_static_paths([StaticPathConfig(url, static_dir, False)])
    else:
        hass.http.register_static_path(url, static_dir, False)  # type: ignore[attr-defined]  # Home Assistant before 2024.7
    await async_register_panel(hass, PAIR_PANEL, "mc-smart-pairing",
                               module_url=f"{url}/pairing.js", require_admin=True)

    from .recipe_panel import register_commands
    register_commands(hass)
    # Hidden page that the IHateCooking app opens to connect its household.
    await async_register_panel(hass, "mc-connect", "mc-connect-panel",
                               module_url=f"{url}/connect.js", require_admin=True)
    # The recipe panel leaves room for the phone's clock itself. Without this, Home Assistant
    # pads it as well and the header sits too low.
    safe_area: dict[str, Any] = ({"handle_safe_area": True}
                 if "handle_safe_area" in inspect.signature(async_register_panel).parameters else {})
    await async_register_panel(hass, "mc-recipes", "mc-recipe-panel",
                               sidebar_title="Monsieur Cooking", sidebar_icon="mdi:chef-hat",
                               module_url=f"{url}/recipes.js", **safe_area)


class SmartOptionsFlow(OptionsFlow):
    def __init__(self, entry: ConfigEntry) -> None:
        self._account = entry

    async def async_step_init(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        is_local = self._account.data.get(CONF_MODE) == MODE_LOCAL
        menu = ["sync", "shopping", "assistant"] if is_local else ["sync", "pair", "wake", "shopping", "assistant"]
        menu.append("relay")
        return self.async_show_menu(step_id="init", menu_options=menu)

    async def async_step_relay(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """Configure separate opt-in and execution identity for the app relay."""
        from .chat_relay import eligible_relay_user, relay_agent_allowed

        current = self._account.options
        users = {user.id: user for user in await self.hass.auth.async_get_users()
                 if eligible_relay_user(user)}
        errors = {}
        values = current if user_input is None else user_input
        enabled = values.get(CONF_RELAY_ENABLED) is True
        agent_id = values.get(CONF_RELAY_AGENT) or None
        user_id = values.get(CONF_RELAY_USER) or None
        if user_input is not None:
            if enabled:
                user = users.get(user_id) if isinstance(user_id, str) else None
                if user is None:
                    errors[CONF_RELAY_USER] = "relay_user_invalid"
                if not agent_id or (user is not None and not relay_agent_allowed(self.hass, user, agent_id)):
                    errors[CONF_RELAY_AGENT] = "relay_agent_invalid"
            if not errors:
                return self.async_create_entry(title="", data={
                    **current, CONF_RELAY_ENABLED: enabled, CONF_RELAY_AGENT: agent_id,
                    CONF_RELAY_USER: user_id,
                })
        return self.async_show_form(step_id="relay", errors=errors, data_schema=vol.Schema({
            vol.Required(CONF_RELAY_ENABLED, default=enabled): bool,
            vol.Optional(CONF_RELAY_AGENT, description={"suggested_value": agent_id}):
                selector.EntitySelector(selector.EntitySelectorConfig(domain="conversation")),
            vol.Optional(CONF_RELAY_USER, description={"suggested_value": user_id if user_id in users else None}):
                selector.SelectSelector(selector.SelectSelectorConfig(
                    options=[selector.SelectOptionDict(value=user.id, label=user.name or user.id)
                             for user in users.values()],
                    mode=selector.SelectSelectorMode.DROPDOWN,
                )),
        }))

    async def async_step_sync_connected(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """Submit of the connected view: the same handler decides what to do."""
        return await self.async_step_sync(user_input)

    async def async_step_sync_paused(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """Submit of the paused view (connected, but syncing is switched off)."""
        return await self.async_step_sync(user_input)

    async def async_step_sync(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """Connection status first. Connected: no address, token or source choice to show."""
        from homeassistant.util import dt as dt_util

        from .firebase_sync import (
            FirebaseSyncError,
            sync_with_firebase,
            validate_connector_token,
            validate_sync_url,
        )
        from .device_switch import SWITCH_DOMAINS as SWITCHABLE_DOMAINS
        from .home_devices import SHAREABLE_DOMAINS

        entry = self._account
        is_local = entry.data.get(CONF_MODE) == MODE_LOCAL
        default_mode = SYNC_MODE_LOCAL_ONLY if is_local else SYNC_MODE_LIDL_PRIMARY
        current_mode = entry.options.get(CONF_SYNC_MODE, default_mode)
        existing_url = str(entry.options.get(CONF_FIREBASE_URL) or "").strip()
        existing_token = str(entry.options.get(CONF_FIREBASE_TOKEN) or "").strip()
        connected = bool(existing_url and existing_token)
        current_shared = list(entry.options.get(CONF_SHARED_DEVICES) or [])
        shared_now = current_shared
        # Empty by default: the app may switch only what the household ticks here, and only shared devices.
        current_switchable = list(entry.options.get(CONF_SWITCHABLE_DEVICES) or [])
        switchable_now = current_switchable
        errors: dict[str, str] = {}
        runtime = loaded_runtimes(self.hass).get(entry.entry_id)
        store = runtime.get("store") if runtime else None

        if user_input is not None:
            # The manual fields sit under "Erweitert" (a collapsed section); flat input stays accepted.
            user_input = {**user_input, **(user_input.get("advanced") or {})}
            if connected:
                # Nothing to choose while connected: the stored mode, address and token stay as they are.
                chosen_mode = current_mode
                fb_url, fb_token = existing_url, existing_token
                if user_input.get("resume_firebase"):
                    chosen_mode = SYNC_MODE_LOCAL_PRIMARY
                if user_input.get("disconnect_firebase"):
                    fb_url, fb_token = "", ""
                    # Disconnecting removes what was shared: nothing stays in the cloud.
                    from .home_devices import async_clear_shared_devices
                    await async_clear_shared_devices(self.hass, existing_url, existing_token)
                    shared_now = []
                    switchable_now = []
                else:
                    shared_now = list(user_input.get(CONF_SHARED_DEVICES, current_shared) or [])
                    picked = user_input.get(CONF_SWITCHABLE_DEVICES, current_switchable) or []
                    # Only a shared device can be switchable: a switch for a device that is not shared is dropped.
                    switchable_now = [entity for entity in picked if entity in shared_now]
            else:
                chosen_mode = user_input.get(CONF_SYNC_MODE, default_mode) if not is_local else current_mode
                if is_local and CONF_SYNC_MODE not in entry.options:
                    # A local account never gets a silent "pause": connecting it syncs.
                    chosen_mode = SYNC_MODE_LOCAL_PRIMARY
                if CONF_FIREBASE_URL in user_input:
                    fb_url = str(user_input.get(CONF_FIREBASE_URL) or "").strip()
                else:
                    fb_url = existing_url
                raw_token = str(user_input.get(CONF_FIREBASE_TOKEN) or "").strip()
                fb_token = raw_token or (existing_token if fb_url else "")
                if fb_url and not validate_sync_url(fb_url):
                    errors[CONF_FIREBASE_URL] = "firebase_url_invalid"
                if fb_token and not validate_connector_token(fb_token):
                    errors[CONF_FIREBASE_TOKEN] = "firebase_token_invalid"
                if bool(fb_url) != bool(fb_token) and not errors:
                    errors["base"] = "firebase_pair_incomplete"

            if not errors:
                if user_input.get("sync_now") and not is_local and not connected and store is not None and runtime is not None:
                    from .kitchen_store import sync_from_lidl
                    try:
                        await sync_from_lidl(
                            store,
                            runtime["client"],
                            overwrite_local=(chosen_mode == SYNC_MODE_LIDL_PRIMARY),
                        )
                    except (McApiError, aiohttp.ClientError, TimeoutError):
                        pass
                if user_input.get("sync_firebase_now") and fb_url and fb_token and store is not None and runtime is not None:
                    try:
                        await sync_with_firebase(
                            store,
                            async_get_clientsession(self.hass),
                            fb_url,
                            fb_token,
                            language=getattr(runtime.get("client"), "language", "de-DE"),
                        )
                    except (FirebaseSyncError, ValueError, aiohttp.ClientError, TimeoutError):
                        pass
                new_options = {**entry.options, CONF_SYNC_MODE: chosen_mode, CONF_SHARED_DEVICES: shared_now,
                               CONF_SWITCHABLE_DEVICES: switchable_now}
                if fb_url and fb_token:
                    new_options[CONF_FIREBASE_URL] = fb_url
                    new_options[CONF_FIREBASE_TOKEN] = fb_token
                else:
                    new_options.pop(CONF_FIREBASE_URL, None)
                    new_options.pop(CONF_FIREBASE_TOKEN, None)
                    if connected:
                        new_options[CONF_RELAY_ENABLED] = False
                return self.async_create_entry(title="", data=new_options)

        if connected and current_mode == SYNC_MODE_LOCAL_ONLY:
            return self.async_show_form(
                step_id="sync_paused",
                data_schema=vol.Schema({
                    vol.Optional("resume_firebase", default=False): bool,
                    vol.Optional("disconnect_firebase", default=False): bool,
                }),
                errors=errors,
            )
        if connected:
            last_ms = 0
            if store is not None:
                last_ms = int((await store._ensure())["firebase_sync"].get("last_sync_ms") or 0)
            last_sync = (
                dt_util.as_local(dt_util.utc_from_timestamp(last_ms / 1000)).strftime("%d.%m.%Y %H:%M")
                if last_ms else "noch nie"
            )
            return self.async_show_form(
                step_id="sync_connected",
                data_schema=vol.Schema({
                    vol.Optional(CONF_SHARED_DEVICES, default=current_shared): selector.EntitySelector(
                        selector.EntitySelectorConfig(domain=list(SHAREABLE_DOMAINS), multiple=True)
                    ),
                    vol.Optional(CONF_SWITCHABLE_DEVICES, default=current_switchable): selector.EntitySelector(
                        selector.EntitySelectorConfig(domain=list(SWITCHABLE_DOMAINS), multiple=True)
                    ),
                    vol.Optional("sync_firebase_now", default=False): bool,
                    vol.Optional("disconnect_firebase", default=False): bool,
                }),
                description_placeholders={"last_sync": last_sync},
                errors=errors,
            )

        shown_url = str((user_input or {}).get(CONF_FIREBASE_URL, existing_url) or "")
        advanced: dict[Any, Any] = {}
        # The source only matters for Lidl accounts without an app: it decides whether Lidl overwrites local changes.
        if not is_local:
            advanced[vol.Required(CONF_SYNC_MODE, default=current_mode)] = selector.SelectSelector(
                selector.SelectSelectorConfig(
                    options=[SYNC_MODE_LOCAL_PRIMARY, SYNC_MODE_LIDL_PRIMARY, SYNC_MODE_LOCAL_ONLY],
                    translation_key=CONF_SYNC_MODE,
                    mode=selector.SelectSelectorMode.LIST,
                )
            )
        advanced[vol.Optional(CONF_FIREBASE_URL, description={"suggested_value": shown_url})] = selector.TextSelector(
            selector.TextSelectorConfig(type=selector.TextSelectorType.URL)
        )
        advanced[vol.Optional(CONF_FIREBASE_TOKEN)] = selector.TextSelector(
            selector.TextSelectorConfig(type=selector.TextSelectorType.PASSWORD)
        )
        advanced[vol.Optional("sync_firebase_now", default=False)] = bool
        fields: dict[Any, Any] = {vol.Optional("advanced"): section(vol.Schema(advanced), {"collapsed": True})}
        if not is_local:
            fields[vol.Optional("sync_now", default=False)] = bool
        return self.async_show_form(step_id="sync", data_schema=vol.Schema(fields), errors=errors)

    async def async_step_assistant(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """Recipe tools for AI assistants: on or off, how much they may do, and house rules."""
        entry = self._account
        if user_input is not None:
            return self.async_create_entry(title="", data={
                **entry.options,
                CONF_AI_TOOLS: bool(user_input.get(CONF_AI_TOOLS)),
                CONF_AI_ACCESS: user_input.get(CONF_AI_ACCESS, "full"),
                CONF_AI_INSTRUCTIONS: (user_input.get(CONF_AI_INSTRUCTIONS) or "").strip(),
                CONF_CHAT_AGENT: user_input.get(CONF_CHAT_AGENT) or None,
            })
        current = entry.options
        return self.async_show_form(step_id="assistant", data_schema=vol.Schema({
            vol.Required(CONF_AI_TOOLS, default=current.get(CONF_AI_TOOLS, True)): bool,
            vol.Required(CONF_AI_ACCESS, default=current.get(CONF_AI_ACCESS, "full")): selector.SelectSelector(
                selector.SelectSelectorConfig(options=list(AI_ACCESS_LEVELS), translation_key=CONF_AI_ACCESS,
                                              mode=selector.SelectSelectorMode.LIST)),
            vol.Optional(CONF_AI_INSTRUCTIONS,
                         description={"suggested_value": current.get(CONF_AI_INSTRUCTIONS) or ""}):
                selector.TextSelector(selector.TextSelectorConfig(multiline=True)),
            vol.Optional(CONF_CHAT_AGENT, description={"suggested_value": current.get(CONF_CHAT_AGENT)}):
                selector.EntitySelector(selector.EntitySelectorConfig(domain="conversation")),
        }))

    async def async_step_shopping(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """The to-do list that recipes go to, how items are written, and staples."""
        entry = self._account
        if user_input is not None:
            return self.async_create_entry(title="", data={
                **entry.options,
                CONF_SHOPPING_LIST: user_input.get(CONF_SHOPPING_LIST) or None,
                CONF_LIST_STYLE: user_input.get(CONF_LIST_STYLE, "auto"),
                CONF_SKIP_STAPLES: bool(user_input.get(CONF_SKIP_STAPLES)),
            })
        current = entry.options
        return self.async_show_form(step_id="shopping", data_schema=vol.Schema({
            vol.Optional(CONF_SHOPPING_LIST, description={"suggested_value": current.get(CONF_SHOPPING_LIST)}):
                selector.EntitySelector(selector.EntitySelectorConfig(domain="todo")),
            vol.Required(CONF_LIST_STYLE, default=current.get(CONF_LIST_STYLE, "auto")): selector.SelectSelector(
                selector.SelectSelectorConfig(options=list(LIST_STYLES), translation_key=CONF_LIST_STYLE,
                                              mode=selector.SelectSelectorMode.LIST)),
            vol.Required(CONF_SKIP_STAPLES, default=bool(current.get(CONF_SKIP_STAPLES))): bool,
        }))

    async def async_step_wake(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        entry = self._account
        errors: dict[str, str] = {}
        if user_input is not None:
            problem = wake_problem(self.hass, user_input)
            if problem is None:
                return self.async_create_entry(title="", data={**entry.options, **wake_options(user_input)})
            errors[CONF_WAKE_SWITCH] = problem
        return self.async_show_form(
            step_id="wake",
            data_schema=wake_schema(entry.options if user_input is None else user_input),
            errors=errors,
        )

    async def async_step_pair(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        entry = self._account
        runtime = loaded_runtimes(self.hass).get(entry.entry_id)
        if not runtime:
            return self.async_abort(reason="account_unavailable")
        errors = {}
        if user_input is not None:
            try:
                code = read_pairing_qr(user_input.get(PAIR_QR_FIELD, ""))
            except ValueError:
                errors["base"] = "invalid_qr"
            else:
                companion_id = entry.data[CONF_COMPANION_APP_ID]
                try:
                    credential = await runtime["client"].pair_smart(code)
                except McApiError:
                    errors["base"] = "pair_rejected"
                except (ValueError, aiohttp.ClientError, TimeoutError):
                    errors["base"] = "pair_unconfirmed"
                else:
                    if (loaded_runtimes(self.hass).get(entry.entry_id) is not runtime
                            or entry.data[CONF_COMPANION_APP_ID] != companion_id):
                        return self.async_abort(reason="account_unavailable")
                    paired = dict(entry.data.get(CONF_SMART_PAIRINGS, {}))
                    paired[code["deviceID"]] = {"companion_id": companion_id, "token": credential}
                    self.hass.config_entries.async_update_entry(
                        entry, data={**entry.data, CONF_SMART_PAIRINGS: paired}
                    )
                    from .pairing_issue import sync_pairing_issues
                    sync_pairing_issues(self.hass, entry, (runtime["coordinator"].data or {}).get("devices"))
                    return self.async_create_entry(title="", data=dict(entry.options))
        return self.async_show_form(
            step_id="pair",
            data_schema=vol.Schema({
                vol.Required(PAIR_QR_FIELD): selector.TextSelector(
                    selector.TextSelectorConfig(type=selector.TextSelectorType.PASSWORD)
                )
            }),
            errors=errors,
            description_placeholders={"scan_link": f"/{PAIR_PANEL}?flow_id={self.flow_id}"},
        )
