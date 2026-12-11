"""Wake a sleeping Smart by switching its smart plug off and on.

A Smart in standby refuses the cloud's connection request (code 80014). Apart
from its knob, a fresh power supply brings it back (seen on 2026-12-11).
"""
from __future__ import annotations

import asyncio
import logging
from collections.abc import Awaitable, Callable

import voluptuous as vol
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers import selector

from .const import CONF_WAKE, CONF_WAKE_SWITCH
from .mcbridge.client import McApiError

_LOGGER = logging.getLogger(__name__)

UNREACHABLE = "80014"
# An awake Smart without a programme draws about 6 W, a sleeping one below 1 W.
BUSY_WATTS = 10
OFF_SECONDS = 20
RETRY_SECONDS = 15
RETRIES = 12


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


def _nothing_running(hass, switch: str) -> bool:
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
    return watts < BUSY_WATTS


async def _power_cycle(hass, switch: str) -> None:
    target = {"entity_id": switch}
    try:
        await hass.services.async_call("switch", "turn_off", target, blocking=True)
        await asyncio.sleep(OFF_SECONDS)
    finally:
        # The plug must not stay off, even when the caller gives up.
        await asyncio.shield(hass.services.async_call("switch", "turn_on", target, blocking=True))


async def connect_waking(hass, switch: str | None, connect: Callable[[], Awaitable[None]]) -> None:
    """Connect; if the Smart is unreachable and idle, power-cycle it and keep trying."""
    try:
        await connect()
        return
    except McApiError as err:
        if switch is None or str(err.code) != UNREACHABLE or not _nothing_running(hass, switch):
            raise
    _LOGGER.info("The Smart cannot be reached; switching %s off and on to wake it", switch)
    await _power_cycle(hass, switch)
    for attempt in range(1, RETRIES + 1):
        await asyncio.sleep(RETRY_SECONDS)
        try:
            await connect()
            return
        except McApiError as err:
            if str(err.code) != UNREACHABLE or attempt == RETRIES:
                raise
