"""Connect an IHateCooking household after one confirmed tap on the page ``/mc-connect``.

The app hands over only its connector token. The server address is never taken from the
link, so a forged link cannot send kitchen data anywhere else than the IHateCooking cloud.
"""

from __future__ import annotations

from typing import Any

import aiohttp
import voluptuous as vol
from homeassistant.components import websocket_api
from homeassistant.core import HomeAssistant
from homeassistant.helpers.aiohttp_client import async_get_clientsession

from .const import (
    CONF_FIREBASE_TOKEN,
    CONF_FIREBASE_URL,
    CONF_SYNC_MODE,
    DOMAIN,
    SYNC_MODE_LOCAL_PRIMARY,
)
from .firebase_sync import (
    DEFAULT_SYNC_URL,
    FirebaseAuthError,
    FirebaseSyncError,
    sync_with_firebase,
    validate_connector_token,
    validate_sync_url,
)
from .kitchen_store import KitchenStore
from .runtime import loaded_runtimes

COMMAND = f"{DOMAIN}/connect"


def register_connect_command(hass: HomeAssistant) -> None:
    websocket_api.async_register_command(hass, connect_command)


async def sync_new_household(
    store: KitchenStore, session: aiohttp.ClientSession, url: str, token: str, *, language: str
) -> dict[str, Any]:
    """The first sync with a household: it has seen nothing yet, so send everything, not only the latest changes."""
    async with store._lock:
        state = (await store._ensure())["firebase_sync"]
        previous = state.get("last_sync_ms")
        state["last_sync_ms"] = 0
    try:
        return await sync_with_firebase(store, session, url, token, language=language)
    except (FirebaseSyncError, ValueError, aiohttp.ClientError, TimeoutError):
        async with store._lock:
            (await store._ensure())["firebase_sync"]["last_sync_ms"] = previous
        raise


@websocket_api.websocket_command(
    {vol.Required("type"): COMMAND, vol.Required("token"): vol.All(str, vol.Length(max=500))}  # type: ignore[dict-item]  # HA accepts voluptuous markers at runtime
)
@websocket_api.require_admin
@websocket_api.async_response
async def connect_command(
    hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]
) -> None:
    token = msg["token"].strip()
    if not validate_connector_token(token):
        connection.send_error(msg["id"], "invalid_token", "Not a connector token")
        return
    loaded = loaded_runtimes(hass)
    entries = [entry for entry in hass.config_entries.async_entries(DOMAIN) if entry.entry_id in loaded]
    if not entries:
        connection.send_error(msg["id"], "no_account", "No loaded account")
        return
    # Reconnect the account that already talks to the app, else the first one.
    entry = next((e for e in entries if e.options.get(CONF_FIREBASE_TOKEN)), entries[0])
    configured = str(entry.options.get(CONF_FIREBASE_URL) or "").strip()
    url = configured if validate_sync_url(configured) else DEFAULT_SYNC_URL
    store = loaded[entry.entry_id]["store"]

    try:
        await sync_new_household(
            store,
            async_get_clientsession(hass),
            url,
            token,
            language=getattr(loaded[entry.entry_id].get("client"), "language", "de-DE"),
        )
    except (FirebaseSyncError, ValueError, aiohttp.ClientError, TimeoutError) as err:
        code = "rejected" if isinstance(err, FirebaseAuthError) else "unreachable"
        connection.send_error(msg["id"], code, "The IHateCooking cloud did not accept the connection")
        return

    options = {**entry.options, CONF_FIREBASE_URL: url, CONF_FIREBASE_TOKEN: token}
    options.setdefault(CONF_SYNC_MODE, SYNC_MODE_LOCAL_PRIMARY)
    hass.config_entries.async_update_entry(entry, options=options)
    # The chat relay reads the token when it starts.
    hass.config_entries.async_schedule_reload(entry.entry_id)
    connection.send_result(msg["id"], {"account": entry.title})
