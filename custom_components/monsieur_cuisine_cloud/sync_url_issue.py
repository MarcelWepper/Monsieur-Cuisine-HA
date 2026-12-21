"""Repair notice while the saved Firebase sync address is not an allowed host (H011).

The Bearer connector token goes to this address, so only the project's Cloud Functions
host is used. A saved address that fails the check is never contacted.
"""
from __future__ import annotations

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers import issue_registry as ir

from .const import CONF_FIREBASE_URL, DOMAIN
from .firebase_sync import validate_sync_url


def _issue_id(entry_id: str) -> str:
    return f"sync_url_refused_{entry_id}"


@callback
def sync_url_issue(hass: HomeAssistant, entry: ConfigEntry) -> None:
    """Create the notice for a refused saved address, remove it once the address is fine or empty."""
    configured = str(entry.options.get(CONF_FIREBASE_URL) or "").strip()
    if configured and not validate_sync_url(configured):
        ir.async_create_issue(
            hass, DOMAIN, _issue_id(entry.entry_id),
            is_fixable=False,
            severity=ir.IssueSeverity.WARNING,
            translation_key="sync_url_refused",
            translation_placeholders={"account": entry.title},
        )
    else:
        ir.async_delete_issue(hass, DOMAIN, _issue_id(entry.entry_id))


@callback
def remove_sync_url_issue(hass: HomeAssistant, entry: ConfigEntry) -> None:
    ir.async_delete_issue(hass, DOMAIN, _issue_id(entry.entry_id))
