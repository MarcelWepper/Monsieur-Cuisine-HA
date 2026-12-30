"""A sidebar page that exists only while a Smart is cooking.

The page ("Kochen") shows the live step, its settings, the timer and every ingredient with its
total. It is registered when a kitchen status sensor reports a cooking state and removed again when
it does not, so it is in the sidebar only during a live cook. The dashboard start page links to it.
"""
from __future__ import annotations

from homeassistant.core import CALLBACK_TYPE, Event, EventStateChangedData, HomeAssistant, callback
from homeassistant.helpers import device_registry as dr, entity_registry as er
from homeassistant.helpers.event import async_track_state_change_event

from .const import DOMAIN
from .mcbridge.payload import clip
from .mcbridge.steps import schritt_info
from .runtime import loaded_runtimes

PANEL = "mc-cooking"
# The kitchen states that mean someone is cooking (the same list the wake-up uses).
COOKING = ("prepare", "start", "running", "pause", "weighing", "preheating", "step_done", "step_stop")
_STATE = f"{DOMAIN}_cooking_panel"


def kitchen_sensors(hass: HomeAssistant, entry_id: str | None = None) -> list[str]:
    """The kitchen status sensors of one account, or of all."""
    registry = er.async_get(hass)
    found = []
    for loaded_id, runtime in loaded_runtimes(hass).items():
        if entry_id not in (None, loaded_id):
            continue
        for device_id in ((runtime["coordinator"].data or {}).get("devices") or {}):
            if entity := registry.async_get_entity_id("sensor", DOMAIN, f"{device_id}_kitchen_status"):
                found.append(entity)
    return found


def is_cooking(hass: HomeAssistant, entry_id: str | None = None) -> bool:
    return any((state := hass.states.get(entity)) is not None and state.state in COOKING
               for entity in kitchen_sensors(hass, entry_id))


_UNREADABLE = ("", "unknown", "unavailable")


def _device_name(hass: HomeAssistant, device: str) -> str | None:
    """The name the user sees in HA (renamed or not), from the device registry."""
    registry = dr.async_get(hass)
    dev = next((found for entry_id in loaded_runtimes(hass)
                if (found := registry.async_get_device_by_identifier((DOMAIN, device), entry_id))), None)
    name = (dev.name_by_user or dev.name) if dev else None
    return clip(" ".join(name.split()), 100) if name and name.strip() else None


def _next_instruction(hass: HomeAssistant, device: str) -> str | None:
    """Text of the step after the running one, from the recipe the Smart is cooking."""
    for runtime in loaded_runtimes(hass).values():
        live = runtime.get("live")
        if live is None or device not in live.recipes:
            continue
        status = live.data.get(device) if live.data else None
        if status is None or not status.step_index:
            return None
        info = schritt_info(live.recipes.get(device), status.serving_size_id, status.step_index + 1)
        text = info.get("text")
        return clip(text, 2000) if isinstance(text, str) and text.strip() else None
    return None


def cooking_details(hass: HomeAssistant, entry_id: str | None = None) -> dict[str, object] | None:
    """What the running Smart is doing, for the app: device, mode, step, next step, settings and time.

    An app is connected to one account and only gets that account's Smart (H031).
    """
    registry = er.async_get(hass)
    for entity in kitchen_sensors(hass, entry_id):
        state = hass.states.get(entity)
        if state is None or state.state not in COOKING:
            continue
        entry = registry.async_get(entity)
        device = entry.unique_id.removesuffix("_kitchen_status") if entry else ""
        details: dict[str, object] = {"state": state.state}
        if name := _device_name(hass, device):
            details["device"] = name
        mode_entity = registry.async_get_entity_id("sensor", DOMAIN, f"{device}_device_mode")
        mode_state = hass.states.get(mode_entity) if mode_entity else None
        if mode_state and mode_state.state not in _UNREADABLE:
            details["mode"] = mode_state.state[:40]
        if next_text := _next_instruction(hass, device):
            details["nextInstruction"] = next_text
        for name, key, limit in (("recipe", "recipe", 200), ("instruction", "instruction", 2000)):
            if isinstance(value := state.attributes.get(name), str):
                details[key] = clip(value, limit)
        for name, key in (("step", "step"), ("steps", "steps"), ("remaining_seconds", "remainingSec"),
                          ("elapsed_seconds", "elapsedSec")):
            if isinstance(value := state.attributes.get(name), int) and value >= 0:
                details[key] = value
        for suffix, key in (("target_temperature", "tempC"), ("speed", "speed")):
            other = registry.async_get_entity_id("sensor", DOMAIN, f"{device}_{suffix}")
            reading = hass.states.get(other) if other else None
            try:
                number = float(reading.state) if reading else 0
            except ValueError:
                continue
            if number > 0:
                details[key] = number
        return details
    return None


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
