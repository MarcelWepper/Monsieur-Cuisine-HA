"""Firebase endpoint derivation for the long-poll chat bridge."""
from __future__ import annotations

import asyncio
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

import aiohttp
import pytest

from homeassistant.core import HomeAssistant

from custom_components.monsieur_cuisine_cloud import chat_relay
from custom_components.monsieur_cuisine_cloud.const import (
    CONF_CHAT_AGENT,
    CONF_FIREBASE_TOKEN,
    CONF_FIREBASE_URL,
)
from custom_components.monsieur_cuisine_cloud.chat_relay import (
    FirebaseRelayError,
    _assistant_reply,
    _handle_job,
    _post,
    relay_url_from_sync_url,
    run_chat_relay,
)


class _FakeResponse:
    def __init__(self, status: int, data: object, *, invalid_json: bool = False) -> None:
        self.status = status
        self.data = data
        self.invalid_json = invalid_json

    async def __aenter__(self) -> _FakeResponse:
        return self

    async def __aexit__(self, *args: object) -> None:
        return None

    async def json(self, content_type: object = None) -> object:
        if self.invalid_json:
            raise ValueError("invalid json")
        return self.data


class _FakeSession:
    def __init__(self, response: _FakeResponse) -> None:
        self.response = response
        self.calls: list[dict[str, object]] = []

    def post(self, url: str, **kwargs: object) -> _FakeResponse:
        self.calls.append({"url": url, **kwargs})
        return self.response


def test_relay_url_uses_the_matching_firebase_function() -> None:
    assert relay_url_from_sync_url(
        "https://europe-west3-example.cloudfunctions.net/haSyncDelta"
    ) == "https://europe-west3-example.cloudfunctions.net/haChatRelay"


@pytest.mark.parametrize(
    "url",
    [
        "http://example.test/haSyncDelta",
        "https://example.test/other",
        "not a URL",
    ],
)
def test_relay_url_rejects_non_firebase_sync_urls(url: str) -> None:
    with pytest.raises(ValueError):
        relay_url_from_sync_url(url)


async def test_post_validates_http_json_and_response_shape() -> None:
    session = _FakeSession(_FakeResponse(200, {"job": None}))
    result = await _post(session, "https://example.test/haChatRelay", "token", {"action": "poll"})
    assert result == {"job": None}
    assert session.calls[0]["headers"] == {"Authorization": "Bearer token"}

    for response in (
        _FakeResponse(401, {"error": "unauthorized"}),
        _FakeResponse(200, {}, invalid_json=True),
        _FakeResponse(200, ["not", "an", "object"]),
    ):
        with pytest.raises(FirebaseRelayError):
            await _post(_FakeSession(response), "https://example.test/haChatRelay", "token", {})

    class _OfflineSession:
        def post(self, url: str, **kwargs: object) -> None:
            raise aiohttp.ClientError("offline")

    with pytest.raises(FirebaseRelayError):
        await _post(_OfflineSession(), "https://example.test/haChatRelay", "token", {})


def test_assistant_reply_handles_missing_text_errors_and_truncation() -> None:
    assert _assistant_reply({"messages": []}) == ""
    assert _assistant_reply({"messages": [{"role": "user", "text": "Hi"}]}) == ""
    assert _assistant_reply({"messages": [{"role": "assistant", "text": "  Hallo  "}]}) == "Hallo"
    assert len(_assistant_reply({"messages": [{"role": "assistant", "text": "x" * 4100}]})) == 4000
    with pytest.raises(FirebaseRelayError):
        _assistant_reply({"messages": [{"role": "assistant", "error": True}]})


async def test_handle_job_completes_or_reports_invalid_jobs(hass: HomeAssistant) -> None:
    entry = SimpleNamespace(options={CONF_CHAT_AGENT: "conversation.koch"})
    session = object()
    job = {
        "id": "job1",
        "uid": "firebase-user",
        "chatId": "wiener-chat",
        "message": "Ist das noch gut?",
        "history": [],
        "language": "de",
        "detectiveMode": True,
    }

    with (
        patch.object(
            chat_relay,
            "chat_command",
            new=AsyncMock(return_value={"messages": [{"role": "assistant", "text": "Vorsichtig prüfen."}]}),
        ) as chat_command,
        patch.object(chat_relay, "_post", new=AsyncMock()) as post,
    ):
        await _handle_job(hass, entry, session, "https://example.test/relay", "token", job)

    assert chat_command.await_args.args[1].id == "firebase:firebase-user"
    assert chat_command.await_args.args[3]["detective_mode"] is True
    assert post.await_args.args[3] == {
        "action": "complete",
        "jobId": "job1",
        "text": "Vorsichtig prüfen.",
    }

    with (
        patch.object(chat_relay, "chat_command", new=AsyncMock()) as chat_command,
        patch.object(chat_relay, "_post", new=AsyncMock()) as post,
    ):
        await _handle_job(hass, entry, session, "https://example.test/relay", "token", {"id": "job2"})

    chat_command.assert_not_awaited()
    assert post.await_args.args[3] == {
        "action": "complete",
        "jobId": "job2",
        "error": "Home Assistant could not process this request.",
    }

    with (
        patch.object(chat_relay, "chat_command", new=AsyncMock(return_value={"messages": []})),
        patch.object(chat_relay, "_post", new=AsyncMock()) as post,
    ):
        await _handle_job(
            hass,
            entry,
            session,
            "https://example.test/relay",
            "token",
            {**job, "id": "job3"},
        )
    assert post.await_args.args[3]["error"] == "Home Assistant could not process this request."


async def test_handle_job_propagates_cancellation(hass: HomeAssistant) -> None:
    job = {"id": "job1", "uid": "u1", "chatId": "c1", "message": "hello"}
    with (
        patch.object(chat_relay, "chat_command", new=AsyncMock(side_effect=asyncio.CancelledError())),
        patch.object(chat_relay, "_post", new=AsyncMock()) as post,
        pytest.raises(asyncio.CancelledError),
    ):
        await _handle_job(
            hass,
            SimpleNamespace(options={}),
            object(),
            "https://example.test/relay",
            "token",
            job,
        )
    post.assert_not_awaited()


async def test_relay_exits_without_configuration_and_rethrows_task_cancellation(
    hass: HomeAssistant,
) -> None:
    await run_chat_relay(
        hass,
        SimpleNamespace(options={CONF_FIREBASE_URL: "http://example.test/haSyncDelta", CONF_FIREBASE_TOKEN: "x"}),
    )
    await run_chat_relay(
        hass,
        SimpleNamespace(
            options={
                CONF_FIREBASE_URL: "https://example.test/haSyncDelta",
                CONF_FIREBASE_TOKEN: "",
            }
        ),
    )

    entry = SimpleNamespace(
        options={
            CONF_FIREBASE_URL: "https://example.test/haSyncDelta",
            CONF_FIREBASE_TOKEN: "hh.conn.secret",
        }
    )
    with (
        patch("custom_components.monsieur_cuisine_cloud.cooking_panel.is_cooking", return_value=False),
        patch.object(chat_relay, "_post", new=AsyncMock(side_effect=asyncio.CancelledError())),
        pytest.raises(asyncio.CancelledError),
    ):
        await run_chat_relay(hass, entry)

    for failure in (FirebaseRelayError("offline"), RuntimeError("unexpected")):
        with (
            patch("custom_components.monsieur_cuisine_cloud.cooking_panel.is_cooking", return_value=False),
            patch.object(chat_relay, "_post", new=AsyncMock(side_effect=[failure, asyncio.CancelledError()])),
            patch.object(chat_relay.asyncio, "sleep", new=AsyncMock()),
            pytest.raises(asyncio.CancelledError),
        ):
            await run_chat_relay(hass, entry)


async def test_open_recipe_job_calls_the_action_and_reports_why_it_failed(hass: HomeAssistant) -> None:
    from homeassistant.core import ServiceCall, SupportsResponse
    from homeassistant.exceptions import HomeAssistantError

    calls: list[dict[str, object]] = []

    async def opened(call: ServiceCall) -> dict[str, object]:
        calls.append(dict(call.data))
        if call.data["recipe_id"] == 2:
            raise HomeAssistantError(translation_domain="monsieur_cuisine_cloud", translation_key="pair_first")
        return {}

    hass.services.async_register("monsieur_cuisine_cloud", "open_recipe_on_smart", opened,
                                 supports_response=SupportsResponse.OPTIONAL)
    entry = SimpleNamespace(options={})
    with patch.object(chat_relay, "_post", AsyncMock()) as post:
        for job_id, recipe_id in (("a", 1), ("b", 2), ("c", None)):
            job = {"id": job_id, "kind": "open_recipe", "recipeId": recipe_id}
            await _handle_job(hass, entry, object(), "https://x", "token", job)
    assert [call["recipe_id"] for call in calls] == [1, 2]
    assert [c.args[3].get("text") or c.args[3].get("error") for c in post.call_args_list] == ["sent", "pair_first", "failed"]


def test_local_emulator_may_use_plain_http() -> None:
    from custom_components.monsieur_cuisine_cloud.chat_relay import FirebaseRelayError, relay_url_from_sync_url

    assert relay_url_from_sync_url("http://127.0.0.1:5001/p/r/haSyncDelta") == "http://127.0.0.1:5001/p/r/haChatRelay"
    try:
        relay_url_from_sync_url("http://example.org/haSyncDelta")
    except (ValueError, FirebaseRelayError):
        return
    raise AssertionError("plain http to another machine must be refused")
