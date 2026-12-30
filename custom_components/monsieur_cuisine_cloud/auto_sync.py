"""What follows each Firebase sync: the to-do list and the appliance account, newest change wins."""
from __future__ import annotations

import logging
from typing import Any

from aiohttp import ClientError
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError

from .const import CONF_MODE, CONF_SHOPPING_LIST, MODE_LOCAL
from .kitchen_store import KitchenStore
from .mcbridge.client import McApiError

_LOGGER = logging.getLogger(__name__)
LISTS_EVERY = 15  # account polls, about half an hour


async def run(hass: HomeAssistant, entry: ConfigEntry, client: Any, store: KitchenStore, poll: int) -> int:
    """Return how many household records changed and should be sent to Firebase again."""
    from .lidl_export import export_to_lidl, import_own_recipes, refresh_from_lidl
    from .shopping_sync import sync_shopping, usable

    changed = 0
    target = entry.options.get(CONF_SHOPPING_LIST)
    if usable(hass, target):
        try:
            changed += await sync_shopping(hass, store, str(target))
        except (HomeAssistantError, KeyError, TimeoutError) as err:
            _LOGGER.warning("MC sync: shopping list not synced: %s", err)
    if entry.data.get(CONF_MODE) != MODE_LOCAL:
        try:
            changed += await refresh_from_lidl(client, store)
            await export_to_lidl(hass, client, store)
            if poll % LISTS_EVERY == 1 and store.export_first is None:
                found = await import_own_recipes(client, store, restore=False)
                changed += found["imported"] + found["updated"]
        except (McApiError, ClientError, TimeoutError) as err:
            _LOGGER.warning("MC sync: recipes not synced with the account: %s", err)
    return changed
