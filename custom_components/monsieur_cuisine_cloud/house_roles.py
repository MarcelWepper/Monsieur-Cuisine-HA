"""Spec H022: the device that stands for a house role (solar, printer, vacuum) and its values.

IHateCooking assigns one device per role (`houseRoles` in the answer of haSyncDelta). The device
is an entity here; its values come from the entities of the same Home Assistant device, chosen by
facts (device class, state class, unit), never by name. When a value cannot be told apart, it is
left out. Printers stay display only; the inverter is never switched.
"""
from __future__ import annotations

import math
from collections.abc import Callable
from typing import Any

from homeassistant.core import HomeAssistant, State
from homeassistant.helpers import entity_registry as er

HOUSE_ROLE_SOURCE = "home_assistant"
# Kind the app shows per role. The vacuum keeps its own kind (switching is governed by device_switch).
ROLE_KIND: dict[str, str] = {"solar": "other", "drucker": "other", "staubsauger": "vacuum"}
_NAME_MAX = 120


def _number(raw: str) -> float | None:
    try:
        value = float(raw)
    except (TypeError, ValueError):
        return None
    return value if math.isfinite(value) else None


def valid_assignments(roles: Any) -> dict[str, dict[str, str]]:
    """Only well-formed assignments of this integration's source; anything else is dropped."""
    if not isinstance(roles, dict):
        return {}
    out: dict[str, dict[str, str]] = {}
    for role, item in roles.items():
        if role not in ROLE_KIND or not isinstance(item, dict):
            continue
        entity_id = item.get("deviceId")
        if item.get("source") != HOUSE_ROLE_SOURCE or not isinstance(entity_id, str) or "." not in entity_id:
            continue
        name = item.get("name")
        out[role] = {"entity_id": entity_id, "name": str(name)[:_NAME_MAX] if isinstance(name, str) else entity_id}
    return out


def _family(hass: HomeAssistant, entity_id: str) -> list[tuple[str, State]]:
    """The entity itself plus the other entities of its Home Assistant device, with their states."""
    registry = er.async_get(hass)
    entry = registry.async_get(entity_id)
    ids = [entity_id]
    if entry is not None and entry.device_id:
        ids = [e.entity_id for e in er.async_entries_for_device(registry, entry.device_id)]
        if entity_id not in ids:
            ids.append(entity_id)
    out: list[tuple[str, State]] = []
    for eid in ids:
        state = hass.states.get(eid)
        if state is not None:
            out.append((eid, state))
    return out


def _only(items: list[tuple[str, State]], predicate: Callable[[State], bool]) -> State | None:
    """The one entity that matches; with zero or several matches the value is not known."""
    matches = [state for _eid, state in items if predicate(state)]
    return matches[0] if len(matches) == 1 else None


def _clamped(state: State | None, low: float, high: float, digits: int) -> float | None:
    if state is None:
        return None
    value = _number(state.state)
    if value is None or not low <= value <= high:
        return None
    return round(value, digits)


def role_readings(hass: HomeAssistant, role: str, entity_id: str) -> dict[str, Any]:
    """The extra readings of a role device. A value that is not certain is left out."""
    items = _family(hass, entity_id)
    out: dict[str, Any] = {}
    if role == "solar":
        energy = _clamped(
            _only(items, lambda s: s.attributes.get("device_class") == "energy"
                  and s.attributes.get("state_class") == "total_increasing"),
            0, 1_000_000, 2,
        )
        if energy is not None:
            out["yieldKwh"] = energy
        battery = _clamped(
            _only(items, lambda s: s.attributes.get("device_class") == "battery"
                  and s.attributes.get("unit_of_measurement") == "%"),
            0, 100, 0,
        )
        if battery is not None:
            out["batteryPercent"] = battery
    elif role == "drucker":
        progress = _clamped(
            _only(items, lambda s: s.attributes.get("unit_of_measurement") == "%"
                  and s.attributes.get("state_class") == "measurement"),
            0, 100, 0,
        )
        if progress is not None:
            out["progressPercent"] = progress
    return out
