"""A sidebar page that exists only while a Smart is cooking.

The page ("Kochen") shows the live step, its settings, the timer and every ingredient with its
total. It is registered when a kitchen status sensor reports a cooking state and removed again when
it does not, so it is in the sidebar only during a live cook. The dashboard start page links to it.
"""
from __future__ import annotations

from homeassistant.core import CALLBACK_TYPE, Event, EventStateChangedData, HomeAssistant, callback
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.event import async_track_state_change_event

from .const import DOMAIN
from .runtime import loaded_runtimes

PANEL = "mc-cooking"
# The kitchen states that mean someone is cooking (the same list the wake-up uses).
COOKING = ("prepare", "start", "running", "pause", "weighing", "preheating", "step_done", "step_stop")
_STATE = f"{DOMAIN}_cooking_panel"


def kitchen_sensors(hass: HomeAssistant) -> list[str]:
    registry = er.async_get(hass)
    found = []
    for runtime in loaded_runtimes(hass).values():
        for device_id in ((runtime["coordinator"].data or {}).get("devices") or {}):
            if entity := registry.async_get_entity_id("sensor", DOMAIN, f"{device_id}_kitchen_status"):
                found.append(entity)
    return found


def is_cooking(hass: HomeAssistant) -> bool:
    return any((state := hass.states.get(entity)) is not None and state.state in COOKING
               for entity in kitchen_sensors(hass))


async def _show(hass: HomeAssistant, wanted: bool) -> None:
    store = hass.data.setdefault(DOMAIN, {})
    shown = store.get(_STATE, False)
    if wanted == shown:
        return
    from homeassistant.components import frontend
    from homeassistant.components.panel_custom import async_register_panel

    if wanted:
        url = store.get("assets_url")
        if url is None or "frontend" not in hass.config.components:
            return
        try:
            await async_register_panel(hass, PANEL, "mc-cooking-panel", sidebar_title="Kochen",
                                       sidebar_icon="mdi:pot-steam", module_url=f"{url}/cooking.js")
        except ValueError:  # already registered
            pass
    else:
        frontend.async_remove_panel(hass, PANEL, warn_if_unknown=False)
    store[_STATE] = wanted


@callback
def sync(hass: HomeAssistant) -> None:
    hass.async_create_task(_show(hass, is_cooking(hass)))


@callback
def setup(hass: HomeAssistant) -> CALLBACK_TYPE:
    """Follow the kitchen status sensors; returns the function that stops following."""
    @callback
    def changed(event: Event[EventStateChangedData]) -> None:
        sync(hass)

    unsubscribe = async_track_state_change_event(hass, kitchen_sensors(hass), changed)
    sync(hass)

    @callback
    def stop() -> None:
        unsubscribe()
        hass.async_create_task(_show(hass, False))

    return stop
