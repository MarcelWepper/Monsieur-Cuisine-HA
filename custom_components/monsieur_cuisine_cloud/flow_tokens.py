"""Lifetime and attempt limit of the sign-in flow tokens (H015).

A token ties the browser's callback and start page to one running setup dialog. It expires
after a quarter of an hour and is dropped after a few wrong guesses, so a leaked link or a
guessing browser cannot keep an old dialog open. Token values are never logged.
"""
from __future__ import annotations

import time
from typing import TYPE_CHECKING, Any

from .const import DATA_FLOW_STARTS, DATA_FLOW_TOKENS, DOMAIN

if TYPE_CHECKING:
    from homeassistant.core import HomeAssistant

DATA_FLOW_EXPIRY = "flow_expiry"
DATA_FLOW_FAILURES = "flow_failures"
FLOW_TOKEN_TTL = 15 * 60.0
MAX_WRONG_TOKENS = 5


def _now() -> float:
    return time.monotonic()


def _data(hass: HomeAssistant) -> dict[str, Any]:
    data: dict[str, Any] = hass.data.setdefault(DOMAIN, {})
    return data


def forget(hass: HomeAssistant, flow_id: str) -> None:
    """Remove everything kept for one flow."""
    data = _data(hass)
    for key in (DATA_FLOW_TOKENS, DATA_FLOW_STARTS, DATA_FLOW_EXPIRY, DATA_FLOW_FAILURES):
        data.get(key, {}).pop(flow_id, None)


def purge_expired(hass: HomeAssistant) -> None:
    expiry: dict[str, float] = _data(hass).get(DATA_FLOW_EXPIRY, {})
    now = _now()
    for flow_id in [flow_id for flow_id, deadline in expiry.items() if deadline <= now]:
        forget(hass, flow_id)


def register(hass: HomeAssistant, flow_id: str, token: str, language: str) -> None:
    purge_expired(hass)
    data = _data(hass)
    data.setdefault(DATA_FLOW_TOKENS, {})[flow_id] = (token, language)
    data.setdefault(DATA_FLOW_EXPIRY, {})[flow_id] = _now() + FLOW_TOKEN_TTL


def pending(hass: HomeAssistant, flow_id: str) -> Any:
    """The stored (token, language) of a live flow, else None."""
    purge_expired(hass)
    return _data(hass).get(DATA_FLOW_TOKENS, {}).get(flow_id)


def wrong_token(hass: HomeAssistant, flow_id: str) -> None:
    """Count a wrong token for a known flow; after too many, the flow's token is dropped."""
    data = _data(hass)
    if flow_id not in data.get(DATA_FLOW_TOKENS, {}):
        return
    failures = data.setdefault(DATA_FLOW_FAILURES, {})
    failures[flow_id] = failures.get(flow_id, 0) + 1
    if failures[flow_id] >= MAX_WRONG_TOKENS:
        forget(hass, flow_id)
