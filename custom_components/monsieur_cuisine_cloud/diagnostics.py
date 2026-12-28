"""Diagnostics download for a Monsieur Cuisine Cloud account.

Contains no credentials, tokens, account or device IDs: config entry data is
redacted, devices are reduced to model and connection fields and renamed
``device_1``, ``device_2`` ….
"""
from __future__ import annotations

from dataclasses import asdict, is_dataclass
from typing import Any

from homeassistant.components.diagnostics import async_redact_data
from homeassistant.core import HomeAssistant

from .const import (
    CONF_AI_INSTRUCTIONS,
    CONF_COMPANION_APP_ID,
    CONF_FIREBASE_TOKEN,
    CONF_JWT,
    CONF_LIDL_REFRESH_TOKEN,
    CONF_REFRESH_TOKEN,
    CONF_RELAY_USER,
    CONF_SHARED_DEVICES,
    CONF_SMART_PAIRINGS,
    CONF_SWITCHABLE_DEVICES,
    CONF_USER_ID,
)
from .runtime import McConfigEntry

TO_REDACT = {
    CONF_AI_INSTRUCTIONS,
    CONF_FIREBASE_TOKEN,
    CONF_JWT,
    CONF_LIDL_REFRESH_TOKEN,
    CONF_REFRESH_TOKEN,
    CONF_COMPANION_APP_ID,
    CONF_USER_ID,
    CONF_RELAY_USER,
    CONF_SMART_PAIRINGS,
    # Lists of house devices that versions before H023 stored.
    CONF_SHARED_DEVICES,
    CONF_SWITCHABLE_DEVICES,
    "token",
    "email",
}

# Device fields that describe the appliance without identifying it.
_DEVICE_FIELDS = ("modelName", "iotConnectionStatus", "firmwareVersion", "softwareVersion", "deviceType")
# Live status fields that could identify the account or a private recipe.
_LIVE_REDACT = {"recipe_id", "recipe_name", "recipe_image", "serving_size_id"}


def _status(value: Any) -> Any:
    if value is None:
        return None
    if not is_dataclass(value):
        return repr(value)
    data = asdict(value)  # type: ignore[arg-type]  # is_dataclass() above also admits classes
    # Raw TLV tags are bytes: show them as hex so the download stays valid JSON.
    data["tags"] = {str(tag): raw.hex() for tag, raw in (data.get("tags") or {}).items()}
    return async_redact_data(data, _LIVE_REDACT)


async def async_get_config_entry_diagnostics(hass: HomeAssistant, entry: McConfigEntry) -> dict[str, Any]:
    runtime = entry.runtime_data
    coordinator = runtime["coordinator"]
    account = runtime.get("account")
    live = runtime.get("live")

    devices = (coordinator.data or {}).get("devices") or {}
    alias = {device_id: f"device_{n}" for n, device_id in enumerate(devices, start=1)}
    account_data = (account.data or {}) if account else {}

    return {
        "entry": {
            "version": entry.version,
            "data": async_redact_data(dict(entry.data), TO_REDACT),
            "options": async_redact_data(dict(entry.options), TO_REDACT),
            "paired_smarts": len(entry.data.get(CONF_SMART_PAIRINGS) or {}),
        },
        "account_poll": {
            "last_update_success": coordinator.last_update_success,
            "own_recipes": (coordinator.data or {}).get("own_recipes"),
            "devices": {
                alias[device_id]: {key: device.get(key) for key in _DEVICE_FIELDS if key in device}
                for device_id, device in devices.items()
            },
        },
        "account_lists": {
            "last_update_success": account.last_update_success if account else None,
            "shopping_list_loaded": account_data.get("shopping") is not None,
            "weekly_planner_loaded": account_data.get("planner") is not None,
        },
        "live": {
            "devices": {
                alias.get(device_id, "unknown_device"): _status(status)
                for device_id, status in ((live.data or {}) if live else {}).items()
            },
        },
    }
