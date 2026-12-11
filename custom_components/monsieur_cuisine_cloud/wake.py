"""Wake a sleeping Smart by switching its smart plug off and on.

Apart from its knob, only a fresh power supply wakes a Smart in standby. The
cloud notices standby about 15 minutes late (seen on 2026-12-11), so the plug's
power meter decides, not the cloud.
"""
from __future__ import annotations

import asyncio
import logging

import voluptuous as vol
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers import selector

from .const import CONF_WAKE, CONF_WAKE_SWITCH

_LOGGER = logging.getLogger(__name__)

# A sleeping Smart draws below 1 W, an awake one without a programme about 6 W.
ASLEEP_WATTS = 3
OFF_SECONDS = 20
# Kitchen states that mean someone is cooking: never cut the power then.
ACTIVE = ("prepare", "start", "running", "pause", "weighing", "preheating", "step_done", "step_stop")


def wake_schema(current) -> vol.Schema:
    """The same two fields during setup and under Configure."""
    return vol.Schema({
        vol.Required(CONF_WAKE, default=bool(current.get(CONF_WAKE))): bool,
        vol.Optional(CONF_WAKE_SWITCH, description={"suggested_value": current.get(CONF_WAKE_SWITCH)}):
            selector.EntitySelector(selector.EntitySelectorConfig(domain="switch")),
    })


def wake_options(user_input) -> dict:
    return {CONF_WAKE: bool(user_input.get(CONF_WAKE)), CONF_WAKE_SWITCH: user_input.get(CONF_WAKE_SWITCH)}


def power_sensor(hass, switch: str) -> str | None:
    """The power meter that belongs to the same device as the plug."""
    registry = er.async_get(hass)
    plug = registry.async_get(switch)
    if plug is None or plug.device_id is None:
        return None
    return next((item.entity_id for item in er.async_entries_for_device(registry, plug.device_id)
                 if item.domain == "sensor" and (item.device_class or item.original_device_class) == "power"), None)


def wake_problem(hass, user_input) -> str | None:
    """Why these settings cannot be saved, as a translation key."""
    if not user_input.get(CONF_WAKE):
        return None
    switch = user_input.get(CONF_WAKE_SWITCH)
    if not switch:
        return "wake_no_switch"
    return None if power_sensor(hass, switch) else "wake_no_power"


def wake_switch(entry) -> str | None:
    """The plug to switch, or None while waking is turned off."""
    options = entry.options or {}
    return options.get(CONF_WAKE_SWITCH) if options.get(CONF_WAKE) else None


def _asleep(hass, switch: str) -> bool:
    plug = hass.states.get(switch)
    if plug is None:
        return False
    if plug.state == "off":
        return True
    if plug.state != "on":
        return False
    sensor = power_sensor(hass, switch)
    reading = hass.states.get(sensor) if sensor else None
    try:
        watts = float(reading.state)
    except (AttributeError, ValueError):
        # Without a reading we cannot know that the Smart is idle.
        return False
    if reading.attributes.get("unit_of_measurement") == "kW":
        watts *= 1000
    return watts < ASLEEP_WATTS


async def _power_cycle(hass, switch: str) -> None:
    target = {"entity_id": switch}
    try:
        await hass.services.async_call("switch", "turn_off", target, blocking=True)
        await asyncio.sleep(OFF_SECONDS)
    finally:
        # The plug must not stay off, even when the caller gives up.
        await asyncio.shield(hass.services.async_call("switch", "turn_on", target, blocking=True))


async def wake_if_asleep(hass, switch: str, kitchen: str | None) -> bool:
    """Power-cycle the plug if it shows a sleeping Smart; True when it did."""
    state = hass.states.get(kitchen) if kitchen else None
    if (state is not None and state.state in ACTIVE) or not _asleep(hass, switch):
        return False
    _LOGGER.info("The Smart is asleep; switching %s off and on to wake it", switch)
    await _power_cycle(hass, switch)
    return True
