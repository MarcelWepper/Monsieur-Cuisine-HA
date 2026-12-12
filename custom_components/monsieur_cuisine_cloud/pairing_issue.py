"""Repair notice while a Monsieur Cuisine Smart of the account is not paired.

Without pairing, the Smart may stay off the vendor cloud (seen on 2026-12-10:
Wi-Fi connected, cloud "DISCONNECT"); after pairing it connected at once and
the live status came through. Pairing is also needed to open recipes on it.
"""
from __future__ import annotations

from typing import Any

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers import issue_registry as ir

from .const import CONF_SMART_PAIRINGS, DOMAIN, LIVE_MODEL


def _issue_id(entry_id: str, device_id: str) -> str:
    return f"smart_not_paired_{entry_id}_{device_id}"


@callback
def sync_pairing_issues(hass: HomeAssistant, entry: ConfigEntry, devices: dict[str, Any] | None) -> None:
    """Create a notice per unpaired Smart and remove it once the Smart is paired."""
    paired = entry.data.get(CONF_SMART_PAIRINGS) or {}
    for device_id, device in (devices or {}).items():
        if device.get("modelName") != LIVE_MODEL:
            continue
        issue_id = _issue_id(entry.entry_id, device_id)
        if device_id in paired:
            ir.async_delete_issue(hass, DOMAIN, issue_id)
        else:
            ir.async_create_issue(
                hass, DOMAIN, issue_id,
                is_fixable=False,
                severity=ir.IssueSeverity.WARNING,
                translation_key="smart_not_paired",
                translation_placeholders={"device": str(device.get("name") or device_id),
                                          "account": entry.title},
            )


@callback
def remove_pairing_issues(hass: HomeAssistant, entry: ConfigEntry) -> None:
    """Drop this account's notices (on unload or removal)."""
    registry = ir.async_get(hass)
    prefix = f"smart_not_paired_{entry.entry_id}_"
    for (domain, issue_id) in list(registry.issues):
        if domain == DOMAIN and issue_id.startswith(prefix):
            ir.async_delete_issue(hass, DOMAIN, issue_id)
