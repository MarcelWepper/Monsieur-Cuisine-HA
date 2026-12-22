"""Stufe 2: the app may switch a light, socket or fan that the household allowed here in Home Assistant.

Safety, checked here again even though the cloud checked it first (defence in depth):
- only lights, sockets (switch) and fans; never locks, alarms, covers or climate;
- only entities on this household's allowlist (option ``switchable_device_ids``, default: none);
- heating devices are never switched ON (OFF stays allowed);
- the job is only run for a fresh request; the cloud drops old ones.
"""
from __future__ import annotations

import re
from typing import Any

from homeassistant.core import HomeAssistant

SWITCH_DOMAINS = ("light", "switch", "fan", "vacuum")
# Per domain, the actions the app may ask for, and the Home Assistant service each one calls.
ACTIONS_BY_DOMAIN: dict[str, frozenset[str]] = {
    "light": frozenset({"on", "off"}),
    "switch": frozenset({"on", "off"}),
    "fan": frozenset({"on", "off"}),
    "vacuum": frozenset({"start", "pause", "return"}),
}
_SERVICE = {
    "on": "turn_on", "off": "turn_off",
    "start": "start", "pause": "pause", "return": "return_to_base",
}
# Heuristic, mirrored in backend/functions/src/device-switch.ts. Matches the entity id or the friendly name.
_HEATING = re.compile(
    r"heiz|heat|radiat|boiler|kessel|ofen|oven|herd|cook|kochfeld|dampf|grill|fritteuse|fryer|kettle|"
    r"wasserkocher|toaster|föhn|fön|dryer|trockner|heater",
    re.IGNORECASE,
)


class SwitchRefused(Exception):
    """Carries the reason key the app words for the user."""

    def __init__(self, reason: str) -> None:
        super().__init__(reason)
        self.translation_key = reason


# Locks, alarms, doors and gates: a plain socket can be named like one, so the name decides.
# Whole words only ("Torte", "Motor" are harmless). Lights are never locks or alarms ("Alarm-Lampe").
# Mirrored in backend/functions/src/device-switch.ts.
_PROTECTED = re.compile(
    r"schloss|lock|alarm|sirene|siren|tür|tuer|door|(^|[^a-zäöüß])(garten|garagen|hof|einfahrts)?tor([^a-zäöüß]|$)",
    re.IGNORECASE,
)
_LIGHT_NAME = re.compile(r"licht|lampe|leuchte|light|lamp", re.IGNORECASE)
# 3D printers are display only (spec H021): no switch at all, not even their chamber lamp (a light entity).
# Mirrored in backend/functions/src/device-switch.ts (PRINTER).
_PRINTER = re.compile(r"drucker|printer|bambu|prusa|creality|anycubic", re.IGNORECASE)


def is_protected(entity_id: str, name: str) -> bool:
    if entity_id.startswith("light.") or _LIGHT_NAME.search(entity_id) or _LIGHT_NAME.search(name):
        return False
    return bool(_PROTECTED.search(entity_id) or _PROTECTED.search(name))


def is_printer(entity_id: str, name: str) -> bool:
    return bool(_PRINTER.search(entity_id) or _PRINTER.search(name))


def is_heating(entity_id: str, name: str) -> bool:
    return bool(_HEATING.search(entity_id) or _HEATING.search(name))


def refusal(
    entity_id: str,
    name: str,
    allowed: list[str] | set[str],
    action: str,
) -> str | None:
    """The reason this action may not run, or None when it may."""
    domain = entity_id.partition(".")[0]
    if domain not in SWITCH_DOMAINS:
        return "not_switchable"
    if is_protected(entity_id, name) or is_printer(entity_id, name):
        return "not_switchable"
    if action not in ACTIONS_BY_DOMAIN[domain]:
        return "action_not_allowed"
    if entity_id not in set(allowed):
        return "not_allowed"
    if action == "on" and is_heating(entity_id, name):
        return "heating_never_on"
    return None


async def switch_device(hass: HomeAssistant, allowed: list[str], job: dict[str, Any]) -> str:
    """Runs one job. Returns the action that ran; raises SwitchRefused with the reason."""
    entity_id = job.get("entityId")
    action = job.get("action")
    if not isinstance(entity_id, str) or not isinstance(action, str):
        raise SwitchRefused("invalid_request")
    state = hass.states.get(entity_id)
    if state is None:
        raise SwitchRefused("not_found")
    name = str(state.attributes.get("friendly_name") or "")
    reason = refusal(entity_id, name, allowed, action)
    if reason:
        raise SwitchRefused(reason)
    await hass.services.async_call(
        entity_id.partition(".")[0], _SERVICE[action], {"entity_id": entity_id}, blocking=True,
    )
    return action
