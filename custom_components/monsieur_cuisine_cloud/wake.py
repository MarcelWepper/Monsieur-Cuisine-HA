"""Wake a sleeping Smart by switching its smart plug off and on.

Apart from its knob, only a fresh power supply wakes a Smart in standby. The
cloud notices standby about 15 minutes late (seen on 2026-12-11), so the plug's
power meter decides, not the cloud.
"""
from __future__ import annotations

import asyncio
import logging
from collections.abc import Mapping
from typing import Any

import probatio as vol
from homeassistant.config_entries import ConfigEntry
from homeassistant.auth.permissions.const import POLICY_CONTROL
from homeassistant.core import Context, HomeAssistant
from homeassistant.exceptions import Unauthorized
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers import selector

from .const import CONF_ASLEEP_WATTS, CONF_WAKE, CONF_WAKE_SWITCH

_LOGGER = logging.getLogger(__name__)

# A sleeping Smart draws below 1 W, an awake one without a programme about 6 W.
ASLEEP_WATTS = 3
OFF_SECONDS = 20
# Kitchen states that mean someone is cooking: never cut the power then.
ACTIVE = ("prepare", "start", "running", "pause", "weighing", "preheating", "step_done", "step_stop")


def wake_schema(current: Mapping[str, Any]) -> vol.Schema:
    """The same two fields during setup and under Configure."""
    return vol.Schema({
        vol.Required(CONF_WAKE, default=bool(current.get(CONF_WAKE))): bool,
        vol.Optional(CONF_WAKE_SWITCH, description={"suggested_value": current.get(CONF_WAKE_SWITCH)}):
            selector.EntitySelector(selector.EntitySelectorConfig(domain="switch")),
        vol.Optional(CONF_ASLEEP_WATTS, default=float(current.get(CONF_ASLEEP_WATTS) or ASLEEP_WATTS)):
            selector.NumberSelector(selector.NumberSelectorConfig(
                min=0.5, max=30, step=0.5, unit_of_measurement="W", mode=selector.NumberSelectorMode.BOX)),
    })


def wake_options(user_input: Mapping[str, Any]) -> dict[str, Any]:
    return {CONF_WAKE: bool(user_input.get(CONF_WAKE)), CONF_WAKE_SWITCH: user_input.get(CONF_WAKE_SWITCH),
            CONF_ASLEEP_WATTS: float(user_input.get(CONF_ASLEEP_WATTS) or ASLEEP_WATTS)}


def asleep_watts(entry: ConfigEntry) -> float:
    """Below this reading the Smart counts as asleep (option, 3 W by default)."""
    options: Mapping[str, Any] = entry.options or {}
    return float(options.get(CONF_ASLEEP_WATTS) or ASLEEP_WATTS)


def power_sensor(hass: HomeAssistant, switch: str) -> str | None:
    """The power meter that belongs to the same device as the plug."""
    registry = er.async_get(hass)
    plug = registry.async_get(switch)
    if plug is None or plug.device_id is None:
        return None
    return next((item.entity_id for item in er.async_entries_for_device(registry, plug.device_id)
                 if item.domain == "sensor" and (item.device_class or item.original_device_class) == "power"), None)


def wake_problem(hass: HomeAssistant, user_input: Mapping[str, Any]) -> str | None:
    """Why these settings cannot be saved, as a translation key."""
    if not user_input.get(CONF_WAKE):
        return None
    switch = user_input.get(CONF_WAKE_SWITCH)
    if not switch:
        return "wake_no_switch"
    return None if power_sensor(hass, switch) else "wake_no_power"


def wake_switch(entry: ConfigEntry) -> str | None:
    """The plug to switch, or None while waking is turned off."""
    options: Mapping[str, Any] = entry.options or {}
    return options.get(CONF_WAKE_SWITCH) if options.get(CONF_WAKE) else None


def _asleep(hass: HomeAssistant, switch: str, threshold: float = ASLEEP_WATTS) -> bool:
    plug = hass.states.get(switch)
    if plug is None:
        return False
    if plug.state == "off":
        return True
    if plug.state != "on":
        return False
    sensor = power_sensor(hass, switch)
    reading = hass.states.get(sensor) if sensor else None
    if reading is None:
        return False
    try:
        watts = float(reading.state)
    except ValueError:
        # Without a reading we cannot know that the Smart is idle.
        return False
    if reading.attributes.get("unit_of_measurement") == "kW":
        watts *= 1000
    return watts < threshold


async def _power_cycle(hass: HomeAssistant, switch: str, context: Context | None) -> None:
    target = {"entity_id": switch}
    try:
        await hass.services.async_call("switch", "turn_off", target, blocking=True, context=context)
        await asyncio.sleep(OFF_SECONDS)
    finally:
        # The plug must not stay off, even when the caller gives up.
        await asyncio.shield(hass.services.async_call("switch", "turn_on", target, blocking=True, context=context))


async def wake_if_asleep(
    hass: HomeAssistant, switch: str, kitchen: str | None, threshold: float = ASLEEP_WATTS,
    *, context: Context | None = None,
) -> bool:
    """Power-cycle the plug if it shows a sleeping Smart; True when it did."""
    state = hass.states.get(kitchen) if kitchen else None
    if (state is not None and state.state in ACTIVE) or not _asleep(hass, switch, threshold):
        return False
    if context is not None and context.user_id is not None:
        user = await hass.auth.async_get_user(context.user_id)
        if user is None or not user.is_active or not user.permissions.check_entity(switch, POLICY_CONTROL):
            raise Unauthorized(context=context, entity_id=switch, permission=POLICY_CONTROL)
        # Recheck after resolving the caller before touching the plug.
        state = hass.states.get(kitchen) if kitchen else None
        if (state is not None and state.state in ACTIVE) or not _asleep(hass, switch, threshold):
            return False
    _LOGGER.info("The Smart is asleep; switching %s off and on to wake it", switch)
    await _power_cycle(hass, switch, context)
    return True
