"""Sign-in flow tokens expire, are dropped after wrong guesses and are removed with the flow (H015)."""
from __future__ import annotations

import base64
import json
import logging
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

from homeassistant.core import HomeAssistant

from custom_components.monsieur_cuisine_cloud import flow_tokens
from custom_components.monsieur_cuisine_cloud.const import DATA_FLOW_STARTS, DATA_FLOW_TOKENS, DOMAIN
from custom_components.monsieur_cuisine_cloud.http import McCallbackView, McStartView


def _state(flow_id: str, token: str) -> str:
    return base64.urlsafe_b64encode(json.dumps({"fid": flow_id, "s": token}).encode()).decode().rstrip("=")


def _req(hass: HomeAssistant, query: dict[str, str]):
    return SimpleNamespace(app={"hass": hass}, query=query, headers={"Accept-Language": "de-DE"})


async def test_a_token_works_inside_its_lifetime_and_not_after(hass: HomeAssistant) -> None:
    flow_tokens.register(hass, "f1", "tok", "de")
    hass.data[DOMAIN][DATA_FLOW_STARTS] = {"f1": "https://lidl.example/auth"}
    assert flow_tokens.pending(hass, "f1") == ("tok", "de")
    start = McStartView()
    assert (await start.get(_req(hass, {"flow": "f1", "s": "tok"}))).status in (200, 302)
    later = flow_tokens._now() + flow_tokens.FLOW_TOKEN_TTL + 1
    with patch.object(flow_tokens, "_now", return_value=later):
        assert flow_tokens.pending(hass, "f1") is None
        assert (await start.get(_req(hass, {"flow": "f1", "s": "tok"}))).status == 400
        assert (await McCallbackView().get(_req(hass, {"state": _state("f1", "tok"), "code": "abc"}))).status == 400
    assert "f1" not in hass.data[DOMAIN][DATA_FLOW_TOKENS]
    assert "f1" not in hass.data[DOMAIN][DATA_FLOW_STARTS]


async def test_an_expired_token_does_not_reach_the_flow(hass: HomeAssistant) -> None:
    flow_tokens.register(hass, "f1", "tok", "de")
    later = flow_tokens._now() + flow_tokens.FLOW_TOKEN_TTL + 1
    with (
        patch.object(flow_tokens, "_now", return_value=later),
        patch.object(hass.config_entries.flow, "async_configure", AsyncMock()) as configure,
    ):
        await McCallbackView().get(_req(hass, {"state": _state("f1", "tok"), "code": "abc"}))
    configure.assert_not_awaited()


async def test_too_many_wrong_tokens_drop_the_flow_token(hass: HomeAssistant) -> None:
    flow_tokens.register(hass, "f1", "tok", "de")
    callback = McCallbackView()
    with patch.object(hass.config_entries.flow, "async_configure", AsyncMock()) as configure:
        for _ in range(flow_tokens.MAX_WRONG_TOKENS):
            await callback.get(_req(hass, {"state": _state("f1", "guess"), "code": "abc"}))
        # the right token no longer works either
        resp = await callback.get(_req(hass, {"state": _state("f1", "tok"), "code": "abc"}))
    assert resp.status == 400
    configure.assert_not_awaited()
    assert flow_tokens.pending(hass, "f1") is None


async def test_wrong_guesses_for_an_unknown_flow_leave_nothing_behind(hass: HomeAssistant) -> None:
    for _ in range(10):
        await McCallbackView().get(_req(hass, {"state": _state("nope", "guess"), "code": "abc"}))
        await McStartView().get(_req(hass, {"flow": "nope", "s": "guess"}))
    assert flow_tokens.DATA_FLOW_FAILURES not in hass.data.get(DOMAIN, {}) or not hass.data[DOMAIN][
        flow_tokens.DATA_FLOW_FAILURES]


async def test_forget_removes_every_trace_of_a_flow(hass: HomeAssistant) -> None:
    flow_tokens.register(hass, "f1", "tok", "de")
    flow_tokens.register(hass, "f2", "tok2", "de")
    hass.data[DOMAIN][DATA_FLOW_STARTS] = {"f1": "https://lidl.example/a", "f2": "https://lidl.example/b"}
    flow_tokens.wrong_token(hass, "f1")
    flow_tokens.forget(hass, "f1")
    assert flow_tokens.pending(hass, "f1") is None
    assert "f1" not in hass.data[DOMAIN][DATA_FLOW_STARTS]
    assert "f1" not in hass.data[DOMAIN][flow_tokens.DATA_FLOW_EXPIRY]
    assert "f1" not in hass.data[DOMAIN][flow_tokens.DATA_FLOW_FAILURES]
    assert flow_tokens.pending(hass, "f2") == ("tok2", "de")


async def test_a_token_is_never_written_to_the_log(hass: HomeAssistant, caplog) -> None:
    flow_tokens.register(hass, "f1", "secret-token-value", "de")
    with caplog.at_level(logging.DEBUG):
        await McCallbackView().get(_req(hass, {"state": _state("f1", "wrong-guess-value"), "code": "code-value-123"}))
        await McStartView().get(_req(hass, {"flow": "f1", "s": "wrong-guess-value"}))
    for secret in ("secret-token-value", "wrong-guess-value", "code-value-123"):
        assert secret not in caplog.text
