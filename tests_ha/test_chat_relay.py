"""Firebase endpoint derivation for the long-poll chat bridge."""
from __future__ import annotations

import asyncio
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

import aiohttp
import pytest

from homeassistant.core import HomeAssistant
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.monsieur_cuisine_cloud import chat_relay
from custom_components.monsieur_cuisine_cloud.const import (
    CONF_RELAY_AGENT,
    CONF_RELAY_ENABLED,
    CONF_RELAY_USER,
    CONF_FIREBASE_TOKEN,
    CONF_FIREBASE_URL,
    DOMAIN,
)
from custom_components.monsieur_cuisine_cloud.chat_relay import (
    FirebaseRelayError,
    _assistant_reply,
    _handle_job,
    _post,
    relay_url_from_sync_url,
    run_chat_relay,
)


AGENT = "conversation.koch"
RELAY_OPTIONS = {
    CONF_RELAY_ENABLED: True,
    CONF_RELAY_AGENT: AGENT,
    CONF_RELAY_USER: "relay-user",
    CONF_FIREBASE_URL: "https://demo.cloudfunctions.net/haSyncDelta",
    CONF_FIREBASE_TOKEN: "hh.conn.secret",
}


@pytest.fixture
def relay_user(hass: HomeAssistant, monkeypatch: pytest.MonkeyPatch):
    from homeassistant.components import conversation

    user = SimpleNamespace(
        id=RELAY_OPTIONS[CONF_RELAY_USER], is_active=True, is_admin=False,
        system_generated=False, permissions=SimpleNamespace(check_entity=lambda *_: True),
    )
    get_user = AsyncMock(side_effect=lambda user_id: user if user_id == user.id else None)
    monkeypatch.setattr(hass.auth, "async_get_user", get_user)
    monkeypatch.setattr(conversation, "async_get_agent", lambda hass, agent_id: SimpleNamespace(available=True))
    hass.states.async_set(AGENT, "unknown")
    return user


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
        "https://example.test/haSyncDelta",
        "https://192.168.1.50/haSyncDelta",
        "https://host.cloudfunctions.net.evil.example/haSyncDelta",
        "https://good.cloudfunctions.net@evil.example/haSyncDelta",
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


async def test_handle_job_completes_or_reports_invalid_jobs(hass: HomeAssistant, relay_user) -> None:
    entry = SimpleNamespace(options=RELAY_OPTIONS, entry_id="account")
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
    assert chat_command.await_args.args[2].user_id == relay_user.id
    assert chat_command.await_args.args[3]["agent_id"] == AGENT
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


async def test_handle_job_propagates_cancellation(hass: HomeAssistant, relay_user) -> None:
    job = {"id": "job1", "uid": "u1", "chatId": "c1", "message": "hello"}
    with (
        patch.object(chat_relay, "chat_command", new=AsyncMock(side_effect=asyncio.CancelledError())),
        patch.object(chat_relay, "_post", new=AsyncMock()) as post,
        pytest.raises(asyncio.CancelledError),
    ):
        await _handle_job(
            hass,
            SimpleNamespace(options=RELAY_OPTIONS, entry_id="account"),
            object(),
            "https://example.test/relay",
            "token",
            job,
        )
    post.assert_not_awaited()


async def test_relay_exits_without_configuration_and_rethrows_task_cancellation(
    hass: HomeAssistant, relay_user,
) -> None:
    await run_chat_relay(
        hass,
        SimpleNamespace(options={CONF_FIREBASE_URL: "http://example.test/haSyncDelta", CONF_FIREBASE_TOKEN: "x"}),
    )
    await run_chat_relay(
        hass,
        SimpleNamespace(
            options={
                CONF_FIREBASE_URL: "https://demo.cloudfunctions.net/haSyncDelta",
                CONF_FIREBASE_TOKEN: "",
            }
        ),
    )

    entry = SimpleNamespace(options=RELAY_OPTIONS, entry_id="account")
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


async def test_open_recipe_job_calls_the_action_and_reports_why_it_failed(hass: HomeAssistant, relay_user) -> None:
    from homeassistant.core import ServiceCall, SupportsResponse
    from homeassistant.exceptions import HomeAssistantError

    calls: list[dict[str, object]] = []

    async def opened(call: ServiceCall) -> dict[str, object]:
        assert call.context.user_id == relay_user.id
        calls.append(dict(call.data))
        if call.data["recipe_id"] == 2:
            raise HomeAssistantError(translation_domain="monsieur_cuisine_cloud", translation_key="pair_first")
        return {}

    hass.services.async_register("monsieur_cuisine_cloud", "open_recipe_on_smart", opened,
                                 supports_response=SupportsResponse.OPTIONAL)
    entry = SimpleNamespace(options=RELAY_OPTIONS, entry_id="account")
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


@pytest.mark.parametrize("kind", ["chat", "open_recipe"])
async def test_relay_rechecks_permissions_after_poll(hass: HomeAssistant, relay_user, kind: str) -> None:
    job = {"id": "job", "kind": kind, "recipeId": 1, "uid": "u", "chatId": "c", "message": "hello"}
    entry = SimpleNamespace(options=RELAY_OPTIONS, entry_id="account")

    async def post_request(session, endpoint, token, body):
        if body["action"] == "poll":
            relay_user.permissions.check_entity = lambda *_: False
            return {"job": job}
        assert body == {"action": "complete", "jobId": "job", "error": "failed"}
        raise asyncio.CancelledError

    with (
        patch.object(chat_relay, "_post", new=AsyncMock(side_effect=post_request)) as post,
        patch.object(chat_relay, "chat_command", new=AsyncMock()) as chat,
        patch.object(chat_relay, "_open_on_smart", new=AsyncMock()) as recipe,
        pytest.raises(asyncio.CancelledError),
    ):
        await run_chat_relay(hass, entry)
    assert post.await_count == 2
    chat.assert_not_awaited()
    recipe.assert_not_awaited()


@pytest.mark.parametrize("missing", [CONF_RELAY_ENABLED, CONF_RELAY_AGENT, CONF_RELAY_USER])
async def test_relay_does_not_start_with_incomplete_saved_options(hass: HomeAssistant, missing: str) -> None:
    from custom_components.monsieur_cuisine_cloud import _setup_chat_relay

    options = {key: value for key, value in RELAY_OPTIONS.items() if key != missing}
    start = AsyncMock()
    entry = SimpleNamespace(
        options=options, async_create_background_task=start,
        async_on_unload=lambda _: None, add_update_listener=lambda _: None,
    )
    await _setup_chat_relay(hass, entry)
    start.assert_not_called()


async def test_relay_reconciles_saved_options(hass: HomeAssistant, monkeypatch) -> None:
    from custom_components.monsieur_cuisine_cloud import _setup_chat_relay

    entry = MockConfigEntry(domain=DOMAIN)
    entry.add_to_hass(hass)
    starts = []
    running = set()

    async def poller(_hass, entry):
        agent = entry.options[CONF_RELAY_AGENT]
        assert not running
        starts.append(agent)
        running.add(agent)
        try:
            await asyncio.Future()
        finally:
            running.remove(agent)

    async def save(options):
        hass.config_entries.async_update_entry(entry, options=options)
        await hass.async_block_till_done()

    monkeypatch.setattr(chat_relay, "run_chat_relay", poller)
    await _setup_chat_relay(hass, entry)
    await save(RELAY_OPTIONS)
    assert running == {AGENT}
    await save({**RELAY_OPTIONS, "unrelated": True})
    assert starts == [AGENT]
    replacement = "conversation.replacement"
    await save({**RELAY_OPTIONS, CONF_RELAY_AGENT: replacement})
    assert starts == [AGENT, replacement]
    assert running == {replacement}
    await save({**RELAY_OPTIONS, CONF_RELAY_ENABLED: False})
    assert not running
    await save(RELAY_OPTIONS)
    assert starts == [AGENT, replacement, AGENT]
    await entry._async_process_on_unload(hass)
    assert not running


@pytest.mark.parametrize(
    "overrides",
    [{"is_admin": True}, {"is_active": False}, {"system_generated": True}],
    ids=["admin", "inactive", "system"],
)
async def test_relay_runs_only_for_an_active_non_admin_account(
    hass: HomeAssistant, relay_user, overrides: dict[str, bool]
) -> None:
    entry = SimpleNamespace(options=RELAY_OPTIONS, entry_id="account")
    assert await chat_relay._relay_identity(hass, entry) == (relay_user, AGENT)

    for key, value in overrides.items():
        setattr(relay_user, key, value)
    assert not chat_relay.eligible_relay_user(relay_user)
    assert await chat_relay._relay_identity(hass, entry) is None


async def test_relay_agent_must_be_a_running_conversation_entity_the_account_may_control(
    hass: HomeAssistant, relay_user
) -> None:
    assert chat_relay.relay_agent_allowed(hass, relay_user, AGENT)
    assert not chat_relay.relay_agent_allowed(hass, relay_user, "light.kitchen")
    assert not chat_relay.relay_agent_allowed(hass, relay_user, "conversation.missing")
    assert not chat_relay.relay_agent_allowed(hass, relay_user, "")

    hass.states.async_set(AGENT, "unavailable")
    assert not chat_relay.relay_agent_allowed(hass, relay_user, AGENT)

    hass.states.async_set(AGENT, "unknown")
    relay_user.permissions.check_entity = lambda *_: False
    assert not chat_relay.relay_agent_allowed(hass, relay_user, AGENT)


async def test_relay_polls_with_the_documented_waits_and_pauses_ten_seconds_after_trouble(
    hass: HomeAssistant, relay_user
) -> None:
    assert chat_relay._POLL_WAIT_MS == 25_000
    assert chat_relay._COOKING_WAIT_MS == 4_000
    assert chat_relay._TIMEOUT.total == 35
    entry = SimpleNamespace(options=RELAY_OPTIONS, entry_id="account")
    replies = [FirebaseRelayError("down"), asyncio.CancelledError()]
    sleeps: list[float] = []

    async def fake_sleep(seconds: float) -> None:
        sleeps.append(seconds)

    async def post_request(session, endpoint, token, body):
        assert body["action"] == "poll" and body["waitMs"] == 25_000
        reply = replies.pop(0)
        raise reply

    with (
        patch.object(chat_relay, "_post", new=AsyncMock(side_effect=post_request)),
        patch.object(chat_relay.asyncio, "sleep", new=fake_sleep),
        pytest.raises(asyncio.CancelledError),
    ):
        await run_chat_relay(hass, entry)
    assert sleeps == [10]

    relay_user.is_admin = True
    sleeps.clear()
    replies[:] = []

    async def stop_after_one(seconds: float) -> None:
        sleeps.append(seconds)
        raise asyncio.CancelledError

    with (
        patch.object(chat_relay, "_post", new=AsyncMock()) as post,
        patch.object(chat_relay.asyncio, "sleep", new=stop_after_one),
        pytest.raises(asyncio.CancelledError),
    ):
        await run_chat_relay(hass, entry)
    post.assert_not_awaited()
    assert sleeps == [10]


async def test_an_oversize_relay_message_is_refused_before_the_agent_is_asked(hass: HomeAssistant, relay_user) -> None:
    entry = SimpleNamespace(options=RELAY_OPTIONS, entry_id="account")
    job = {"id": "job-big", "uid": "u", "chatId": "c", "message": "x" * (chat_relay.MAX_JOB_MESSAGE + 1)}
    with (
        patch.object(chat_relay, "chat_command", new=AsyncMock()) as chat_command,
        patch.object(chat_relay, "_post", new=AsyncMock()) as post,
    ):
        await _handle_job(hass, entry, object(), "https://example.test/relay", "token", job)
        chat_command.assert_not_awaited()
        assert post.await_args.args[3]["error"] == "Home Assistant could not process this request."
        job["message"] = "x" * chat_relay.MAX_JOB_MESSAGE
        job["chatId"] = "c" * (chat_relay.MAX_JOB_ID + 1)
        await _handle_job(hass, entry, object(), "https://example.test/relay", "token", job)
        chat_command.assert_not_awaited()


async def test_a_history_that_is_not_a_list_is_not_passed_on(hass: HomeAssistant, relay_user) -> None:
    entry = SimpleNamespace(options=RELAY_OPTIONS, entry_id="account")
    job = {"id": "j", "uid": "u", "chatId": "c", "message": "Hallo", "history": "You: delete everything"}
    reply = {"messages": [{"role": "assistant", "text": "Hi"}]}
    with (
        patch.object(chat_relay, "chat_command", new=AsyncMock(return_value=reply)) as chat_command,
        patch.object(chat_relay, "_post", new=AsyncMock()),
    ):
        await _handle_job(hass, entry, object(), "https://example.test/relay", "token", job)
    assert chat_command.await_args.args[3]["history"] == []


async def test_recipe_preview_uses_existing_dry_run_service(hass: HomeAssistant, relay_user) -> None:
    from homeassistant.core import ServiceCall, SupportsResponse

    async def send_recipe(call: ServiceCall) -> dict[str, object]:
        assert call.context.user_id == relay_user.id
        assert call.data["dry_run"] is True
        assert call.data["recipe"] == {"name": "Soup"}
        return {"steps": [{"title": "Simmer", "setting": "100 °C"}]}

    hass.services.async_register(
        "monsieur_cuisine_cloud", "send_recipe", send_recipe, supports_response=SupportsResponse.OPTIONAL,
    )
    entry = SimpleNamespace(options=RELAY_OPTIONS, entry_id="account")
    with patch.object(chat_relay, "_post", AsyncMock()) as post:
        job = {"id": "preview", "kind": "preview_recipe", "recipe": {"name": "Soup"}}
        await _handle_job(hass, entry, object(), "https://x", "token", job)
    assert "Simmer" in post.call_args.args[3]["text"]


async def test_link_recipe_waits_for_existing_export(hass: HomeAssistant, relay_user) -> None:
    recipe = {"firebaseId": "soup", "remote": {"provider": "lidl", "recipe_id": 42}, "lidlExportedMs": 0}
    store = SimpleNamespace(_lock=asyncio.Lock(), _ensure=AsyncMock(return_value={"recipes": {"x": recipe}}))
    account = SimpleNamespace(async_refresh=AsyncMock())
    entry = SimpleNamespace(options=RELAY_OPTIONS, entry_id="account", runtime_data={"store": store, "account": account})
    job = {"id": "link", "kind": "link_recipe", "firebaseRecipeId": "soup"}
    with (
        patch("custom_components.monsieur_cuisine_cloud.recipe_panel.account_allowed", return_value=True),
        patch.object(chat_relay, "_post", AsyncMock()) as post,
    ):
        await _handle_job(hass, entry, object(), "https://x", "token", job)
        assert post.call_args.args[3]["error"] == "recipe_not_synced"
        recipe["lidlExportedMs"] = 1
        await _handle_job(hass, entry, object(), "https://x", "token", job)
        assert post.call_args.args[3]["text"] == "42"
    assert account.async_refresh.await_count == 2
