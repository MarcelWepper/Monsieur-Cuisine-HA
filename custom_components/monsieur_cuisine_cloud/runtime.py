"""Per-account runtime data, kept on the config entry (``entry.runtime_data``)."""
from __future__ import annotations

from typing import TYPE_CHECKING, Any, TypedDict

from homeassistant.config_entries import ConfigEntry, ConfigEntryState
from homeassistant.core import HomeAssistant

from .const import DOMAIN

if TYPE_CHECKING:
    from .coordinator import McAccountCoordinator, McCoordinator, McLiveCoordinator
    from .kitchen_store import KitchenStore
    from .mcbridge.client import McClient


class McRuntimeData(TypedDict, total=False):
    """What a loaded account holds while it runs."""

    client: Any
    store: KitchenStore
    coordinator: McCoordinator
    account: McAccountCoordinator
    live: McLiveCoordinator
    panel_previews: dict[str, Any]


type McConfigEntry = ConfigEntry[McRuntimeData]

_RUNNING = (ConfigEntryState.LOADED, ConfigEntryState.SETUP_IN_PROGRESS)


def loaded_runtimes(hass: HomeAssistant) -> dict[str, McRuntimeData]:
    """Runtime data of every account that is set up, by config entry ID."""
    return {
        entry.entry_id: entry.runtime_data
        for entry in hass.config_entries.async_entries(DOMAIN)
        if entry.state in _RUNNING and getattr(entry, "runtime_data", None) is not None
    }
