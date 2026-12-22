"""Shares the Home Assistant devices the household ticks with IHateCooking (Weg A).

Only ticked devices leave Home Assistant. The domain allowlist below is the guard: locks,
alarms, covers, cameras and climate never leave, even if they were ticked by hand.
"""
from __future__ import annotations

import logging
from typing import Any

from homeassistant.core import HomeAssistant, State
from homeassistant.helpers import entity_registry as er

from .house_roles import ROLE_KIND, role_readings, valid_assignments
from .const import (
    CONF_FIREBASE_TOKEN,
    CONF_FIREBASE_URL,
    CONF_SHARED_DEVICES,
    CONF_SYNC_MODE,
    DOMAIN,
    SYNC_MODE_LOCAL_ONLY,
)

_LOGGER = logging.getLogger(__name__)

SHAREABLE_DOMAINS = ("light", "switch", "fan", "vacuum", "sensor")
DEVICE_SOURCE = "home_assistant"
# hass.data key: per config entry, the house roles the cloud assigned (Spec H022).
HOUSE_ROLES_KEY = f"{DOMAIN}_house_roles"
MAX_SHARED_DEVICES = 200
_UNREACHABLE = ("unavailable", "unknown")
_NAME_MAX = 120


def device_kind(domain: str, device_class: str | None) -> str | None:
    """Maps a Home Assistant domain to the shared device kinds; None means not shareable."""
    if domain == "light":
        return "light"
    if domain == "switch":
        return "plug"
    if domain == "fan":
        return "extractor"
    if domain == "vacuum":
        return "vacuum"
    if domain == "sensor" and device_class in ("temperature", "humidity"):
        return "sensor"
    return None


def _number(raw: str) -> float | None:
    try:
        return float(raw)
    except (TypeError, ValueError):
        return None


def _clamp(value: float, low: float, high: float) -> float:
    return round(min(high, max(low, value)), 1)


def device_readings(domain: str, device_class: str | None, state: State) -> dict[str, Any]:
    """Only the shared reading keys; a value we cannot read is left out, never guessed."""
    raw = state.state
    if raw in _UNREACHABLE:
        return {}
    if domain in ("light", "switch", "fan"):
        return {"on": raw == "on"}
    if domain == "vacuum":
        # HA vacuum states: cleaning, returning (driving back to the dock) and running are active;
        # docked, idle, paused and error are not. "docked" is only claimed when HA says so: "idle"
        # may or may not be on the dock, so it stays unknown.
        readings: dict[str, Any] = {"running": raw in ("cleaning", "returning")}
        if raw == "docked":
            readings["docked"] = True
        elif raw in ("cleaning", "returning", "paused"):
            readings["docked"] = False
        return readings
    value = _number(raw)
    if value is None:
        return {}
    unit = state.attributes.get("unit_of_measurement")
    if device_class == "humidity":
        return {"humidityPercent": _clamp(value, 0, 100)} if unit == "%" else {}
    if device_class == "temperature":
        if unit == "°F":
            value = (value - 32) * 5 / 9
        elif unit != "°C":
            return {}
        return {"temperatureC": _clamp(value, -50, 300)}
    return {}


def build_home_devices(
    hass: HomeAssistant, shared_ids: list[str], roles: dict[str, dict[str, str]] | None = None,
) -> list[dict[str, Any]]:
    """The complete shared set right now. Missing or non-shareable entities are simply not listed.

    ``roles`` (Spec H022): the devices that stand for a house role are sent even when they were not
    ticked, with the kind of their role and the values that role can be sure of.
    """
    registry = er.async_get(hass)
    role_of: dict[str, str] = {}
    for role, assignment in (roles or {}).items():
        role_of.setdefault(assignment["entity_id"], role)
    ids = sorted(set(shared_ids) | set(role_of))[:MAX_SHARED_DEVICES]
    items: list[dict[str, Any]] = []
    for entity_id in ids:
        domain = entity_id.partition(".")[0]
        if domain not in SHAREABLE_DOMAINS:
            continue
        own = registry.async_get(entity_id)
        if own is not None and own.platform == DOMAIN:
            continue  # Monsieur Cooking's own entities are not kitchen devices to share
        state = hass.states.get(entity_id)
        if state is None:
            continue
        device_class = state.attributes.get("device_class")
        role = role_of.get(entity_id)
        if role is not None:
            kind: str | None = ROLE_KIND[role]
        else:
            kind = device_kind(domain, device_class)
        if kind is None:
            continue
        item: dict[str, Any] = {
            "id": entity_id,
            "source": DEVICE_SOURCE,
            "name": str(state.attributes.get("friendly_name") or entity_id)[:_NAME_MAX],
            "kind": kind,
            "reachable": state.state not in _UNREACHABLE,
            "readings": {
                **device_readings(domain, device_class, state),
                **(role_readings(hass, role, entity_id) if role is not None else {}),
            },
            "updatedAtMs": int(state.last_updated.timestamp() * 1000),
        }
        items.append(item)
    return items


def _sync_url_and_token(entry: Any) -> tuple[str, str]:
    return (
        str(entry.options.get(CONF_FIREBASE_URL) or "").strip(),
        str(entry.options.get(CONF_FIREBASE_TOKEN) or "").strip(),
    )


async def async_push_shared_devices(hass: HomeAssistant, entry: Any) -> None:
    """Sends the complete shared set; unticked devices are deleted in the cloud by replace."""
    from homeassistant.helpers.aiohttp_client import async_get_clientsession

    from .firebase_sync import FirebaseSyncAdapter, FirebaseSyncError

    url, token = _sync_url_and_token(entry)
    if not url or not token or entry.options.get(CONF_SYNC_MODE) == SYNC_MODE_LOCAL_ONLY:
        return
    shared = list(entry.options.get(CONF_SHARED_DEVICES) or [])
    try:
        adapter = FirebaseSyncAdapter(async_get_clientsession(hass), url, token)
        roles_by_entry = hass.data.setdefault(HOUSE_ROLES_KEY, {})
        result = await adapter.push_devices(build_home_devices(hass, shared, roles_by_entry.get(entry.entry_id)))
        # The answer tells which device stands for which house role (Spec H022). The next push uses it.
        roles_by_entry[entry.entry_id] = valid_assignments((result or {}).get("houseRoles"))
    except (FirebaseSyncError, ValueError) as err:
        _LOGGER.debug("Sharing devices with IHateCooking skipped: %s", err)


async def async_clear_shared_devices(hass: HomeAssistant, url: str, token: str) -> None:
    """Disconnecting removes everything that was shared; best effort, the connection is gone anyway."""
    from homeassistant.helpers.aiohttp_client import async_get_clientsession

    from .firebase_sync import FirebaseSyncAdapter, FirebaseSyncError

    try:
        await FirebaseSyncAdapter(async_get_clientsession(hass), url, token).push_devices([])
    except (FirebaseSyncError, ValueError) as err:
        _LOGGER.debug("Removing shared devices on disconnect failed: %s", err)
