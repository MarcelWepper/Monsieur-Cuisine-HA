"""Long-poll chat relay for requests authenticated by the IHateCooking connector."""
from __future__ import annotations

import asyncio
import json
import logging
from types import SimpleNamespace
from typing import Any
from urllib.parse import urlsplit, urlunsplit

import aiohttp
from homeassistant.auth.models import User
from homeassistant.auth.permissions.const import POLICY_CONTROL
from homeassistant.const import STATE_UNAVAILABLE
from homeassistant.core import Context, HomeAssistant
from homeassistant.helpers.aiohttp_client import async_get_clientsession

from .chat import chat_command
from .const import (
    ATTR_CONNECT_IF_NEEDED,
    ATTR_DRY_RUN,
    ATTR_RECIPE,
    ATTR_RECIPE_ID,
    CONF_RELAY_AGENT,
    CONF_RELAY_ENABLED,
    CONF_RELAY_USER,
    CONF_SHARED_DEVICES,
    CONF_FIREBASE_TOKEN,
    CONF_FIREBASE_URL,
    CONF_SWITCHABLE_DEVICES,
    DOMAIN,
    SERVICE_OPEN_RECIPE,
    SERVICE_SEND_RECIPE,
)
from .device_switch import _SERVICE, SwitchRefused, refusal
from .firebase_sync import validate_sync_url
from .recipe_services import ATTR_CONFIG_ENTRY_ID
from .runtime import McConfigEntry

_LOGGER = logging.getLogger(__name__)
_POLL_WAIT_MS = 25_000
# While someone cooks the app shows the step, so report more often.
_COOKING_WAIT_MS = 4_000
_TIMEOUT = aiohttp.ClientTimeout(total=35)


class FirebaseRelayError(Exception):
    """Raised when the HA chat relay endpoint rejects or fails a request."""


def relay_url_from_sync_url(sync_url: str) -> str:
    """Map the configured haSyncDelta endpoint to its matching chat relay."""
    parsed = urlsplit((sync_url or "").strip())
    # The same host rule as the data sync (H011): the connector token only goes to the known host.
    if not validate_sync_url(sync_url) or not parsed.path.rstrip("/").endswith("/haSyncDelta"):
        raise ValueError("Firebase sync URL must be an allowed host and end in /haSyncDelta")
    path = parsed.path.rstrip("/")[:-len("haSyncDelta")] + "haChatRelay"
    return urlunsplit((parsed.scheme, parsed.netloc, path, "", ""))


async def _post(
    session: aiohttp.ClientSession,
    endpoint: str,
    token: str,
    body: dict[str, Any],
) -> dict[str, Any]:
    try:
        async with session.post(
            endpoint,
            json=body,
            headers={"Authorization": f"Bearer {token}"},
            timeout=_TIMEOUT,
        ) as response:
            data = await response.json(content_type=None)
            if response.status != 200:
                raise FirebaseRelayError(f"Chat relay returned HTTP {response.status}")
    except FirebaseRelayError:
        raise
    except (aiohttp.ClientError, TimeoutError, ValueError) as err:
        raise FirebaseRelayError("Chat relay request failed") from err
    if not isinstance(data, dict):
        raise FirebaseRelayError("Chat relay returned an invalid response")
    return data


def _assistant_reply(chat: dict[str, Any]) -> str:
    messages = chat.get("messages")
    if not isinstance(messages, list):
        return ""
    for message in reversed(messages):
        if isinstance(message, dict) and message.get("role") == "assistant":
            if message.get("error") is True:
                raise FirebaseRelayError("The configured Home Assistant agent reported an error")
            text = message.get("text")
            return text.strip()[:4000] if isinstance(text, str) else ""
    return ""


def eligible_relay_user(user: User) -> bool:
    """Only active, non-admin household accounts can run relay requests."""
    return user.is_active and not user.is_admin and not user.system_generated


def relay_agent_allowed(hass: HomeAssistant, user: User, agent_id: str) -> bool:
    """Require a running conversation entity the relay account can control."""
    if not isinstance(agent_id, str) or not agent_id.startswith("conversation."):
        return False
    state = hass.states.get(agent_id)
    if state is None or state.state == STATE_UNAVAILABLE:
        return False
    if not user.permissions.check_entity(agent_id, POLICY_CONTROL):
        return False
    from homeassistant.components.conversation import async_get_agent

    try:
        agent = async_get_agent(hass, agent_id)
    except KeyError:
        return False
    return bool(getattr(agent, "available", False))


async def _relay_identity(hass: HomeAssistant, entry: McConfigEntry) -> tuple[User, str] | None:
    options = entry.options
    if options.get(CONF_RELAY_ENABLED) is not True:
        return None
    user_id = options.get(CONF_RELAY_USER)
    agent_id = options.get(CONF_RELAY_AGENT)
    if not user_id or not agent_id:
        return None
    user = await hass.auth.async_get_user(user_id)
    if user is None or not eligible_relay_user(user) or not relay_agent_allowed(hass, user, agent_id):
        return None
    return user, agent_id


async def _switch_on_behalf(
    hass: HomeAssistant, entry: McConfigEntry, user: User, context: Context, job: dict[str, Any],
) -> str:
    entity_id, action = job.get("entityId"), job.get("action")
    if not isinstance(entity_id, str) or not isinstance(action, str):
        raise SwitchRefused("invalid_request")
    state = hass.states.get(entity_id)
    if state is None:
        raise SwitchRefused("not_found")
    allowed = set(entry.options.get(CONF_SWITCHABLE_DEVICES) or [])
    allowed.intersection_update(entry.options.get(CONF_SHARED_DEVICES) or [])
    reason = refusal(entity_id, str(state.attributes.get("friendly_name") or ""), allowed, action)
    if reason:
        raise SwitchRefused(reason)
    if not user.permissions.check_entity(entity_id, POLICY_CONTROL):
        raise SwitchRefused("failed")
    await hass.services.async_call(
        entity_id.partition(".")[0], _SERVICE[action], {"entity_id": entity_id},
        blocking=True, context=context,
    )
    return action


async def _open_on_smart(
    hass: HomeAssistant, entry: McConfigEntry, context: Context, job: dict[str, Any],
) -> str:
    """The app's "send to the Smart" button: the same action the panel uses."""
    recipe_id = job.get("recipeId")
    if not isinstance(recipe_id, int) or isinstance(recipe_id, bool):
        raise FirebaseRelayError("Open request without a recipe id")
    await hass.services.async_call(
        DOMAIN, SERVICE_OPEN_RECIPE,
        {ATTR_RECIPE_ID: recipe_id, ATTR_CONNECT_IF_NEEDED: True, ATTR_CONFIG_ENTRY_ID: entry.entry_id},
        blocking=True, context=context, return_response=True,
    )
    return "sent"


# Input from the app is untrusted: its permissions are the relay user's, so its size is bounded (H013).
MAX_JOB_MESSAGE = 4000
MAX_JOB_ID = 200


async def _preview_recipe(
    hass: HomeAssistant, entry: McConfigEntry, context: Context, job: dict[str, Any],
) -> str:
    recipe = job.get("recipe")
    if not isinstance(recipe, dict):
        raise FirebaseRelayError("Conversion request without a recipe")
    result = await hass.services.async_call(
        DOMAIN, SERVICE_SEND_RECIPE,
        {ATTR_RECIPE: recipe, ATTR_DRY_RUN: True, ATTR_CONFIG_ENTRY_ID: entry.entry_id},
        blocking=True, context=context, return_response=True,
    )
    if result is None:
        raise FirebaseRelayError("Missing recipe conversion result")
    return json.dumps({"steps": result["steps"], "instructions": result.get("preview", "")}, ensure_ascii=False)


async def _linked_recipe_for_app(
    hass: HomeAssistant, entry: McConfigEntry, user: User, job: dict[str, Any],
) -> str:
    from .lidl_export import linked_id
    from .recipe_panel import account_allowed

    recipe_id = job.get("firebaseRecipeId")
    if not isinstance(recipe_id, str) or not recipe_id:
        raise FirebaseRelayError("Missing app recipe ID")
    if not account_allowed(hass, user, entry.entry_id, POLICY_CONTROL):
        raise SwitchRefused("not_allowed")
    store = entry.runtime_data.get("store")
    account = entry.runtime_data.get("account")
    if store is None or account is None:
        raise SwitchRefused("no_home_assistant")

    # The account refresh already syncs Firebase and exports recipes. Sharing that
    # path prevents the relay and scheduled sync from creating separate copies.
    await account.async_request_refresh()
    async with store._lock:
        recipes = (await store._ensure())["recipes"]
        for recipe in recipes.values():
            if recipe.get("firebaseId") == recipe_id:
                remote_id = linked_id(recipe)
                if remote_id and (recipe.get("lidlExportedMs") or recipe.get("lidlExportedMs") is None):
                    return str(remote_id)
                break
    raise SwitchRefused("recipe_not_synced")


async def _handle_job(
    hass: HomeAssistant,
    entry: McConfigEntry,
    session: aiohttp.ClientSession,
    endpoint: str,
    token: str,
    job: dict[str, Any],
) -> None:
    job_id = job.get("id")
    if not isinstance(job_id, str) or not job_id:
        return
    identity = await _relay_identity(hass, entry)
    if identity is None:
        await _post(session, endpoint, token, {"action": "complete", "jobId": job_id, "error": "failed"})
        return
    user, agent_id = identity
    context = Context(user_id=user.id)
    if job.get("kind") == "switch_device":
        try:
            result = await _switch_on_behalf(hass, entry, user, context, job)
            body = {"action": "complete", "jobId": job_id, "text": result}
        except asyncio.CancelledError:
            raise
        except SwitchRefused as err:
            body = {"action": "complete", "jobId": job_id, "error": err.translation_key}
        except Exception as err:
            _LOGGER.warning("Switching a device for the app failed (%s)", type(err).__name__)
            body = {"action": "complete", "jobId": job_id, "error": "failed"}
        await _post(session, endpoint, token, body)
        return
    if job.get("kind") in {"open_recipe", "preview_recipe", "link_recipe"}:
        try:
            if job["kind"] == "open_recipe":
                result = await _open_on_smart(hass, entry, context, job)
            elif job["kind"] == "preview_recipe":
                result = await _preview_recipe(hass, entry, context, job)
            else:
                result = await _linked_recipe_for_app(hass, entry, user, job)
            body = {"action": "complete", "jobId": job_id, "text": result}
        except asyncio.CancelledError:
            raise
        except Exception as err:
            _LOGGER.warning("Processing a recipe for the app failed (%s)", type(err).__name__)
            # The key says why (pair_first, connection_unconfirmed, ...); the app words it.
            reason = str(getattr(err, "translation_key", None) or "failed")[:100]
            body = {"action": "complete", "jobId": job_id, "error": reason}
        await _post(session, endpoint, token, body)
        return
    try:
        uid = job.get("uid")
        message = job.get("message")
        chat_id = job.get("chatId")
        if not (isinstance(job_id, str) and isinstance(uid, str) and isinstance(message, str) and isinstance(chat_id, str)
                and all(value for value in (job_id, uid, message, chat_id))):
            raise FirebaseRelayError("Chat relay job is missing required fields")
        if len(message) > MAX_JOB_MESSAGE or len(chat_id) > MAX_JOB_ID or len(uid) > MAX_JOB_ID:
            raise FirebaseRelayError("Chat relay job is too large")
        history = job.get("history")

        # App UIDs scope transcripts. The dedicated HA user authorizes actions.
        chat = await chat_command(
            hass,
            SimpleNamespace(id=f"firebase:{uid}"),
            context,
            {
                "action": "chat_send",
                "chat_id": chat_id,
                "create_if_missing": True,
                "text": message,
                "history": history if isinstance(history, list) else [],
                "language": job.get("language") or hass.config.language or "en",
                "agent_id": agent_id,
                "detective_mode": job.get("detectiveMode") is True,
            },
        )
        reply = _assistant_reply(chat)
        if not reply:
            raise FirebaseRelayError("The configured Home Assistant agent returned no text")
        await _post(session, endpoint, token, {"action": "complete", "jobId": job_id, "text": reply})
    except asyncio.CancelledError:
        raise
    except Exception as err:
        _LOGGER.warning("Home Assistant chat job failed (%s)", type(err).__name__)
        if isinstance(job_id, str) and job_id:
            await _post(
                session,
                endpoint,
                token,
                {"action": "complete", "jobId": job_id, "error": "Home Assistant could not process this request."},
            )


async def run_chat_relay(hass: HomeAssistant, entry: McConfigEntry) -> None:
    """Poll Firebase for app chat jobs while reporting HA and live cooking availability."""
    if entry.options.get(CONF_RELAY_ENABLED) is not True:
        return
    sync_url = str(entry.options.get(CONF_FIREBASE_URL) or "").strip()
    token = str(entry.options.get(CONF_FIREBASE_TOKEN) or "").strip()
    try:
        endpoint = relay_url_from_sync_url(sync_url)
    except ValueError as err:
        _LOGGER.warning("Firebase chat relay is disabled: %s", err)
        return
    if not token:
        return

    session = async_get_clientsession(hass)
    while not hass.is_stopping:
        try:
            if (entry.options.get(CONF_RELAY_ENABLED) is not True
                or entry.options.get(CONF_FIREBASE_URL) != sync_url
                or entry.options.get(CONF_FIREBASE_TOKEN) != token):
                return
            if await _relay_identity(hass, entry) is None:
                await asyncio.sleep(10)
                continue
            from .cooking_panel import cooking_details, is_cooking

            cooking = cooking_details(hass)
            response = await _post(
                session,
                endpoint,
                token,
                {
                    "action": "poll",
                    "waitMs": _COOKING_WAIT_MS if cooking else _POLL_WAIT_MS,
                    "cookingActive": is_cooking(hass),
                    "cooking": cooking,
                },
            )
            if (entry.options.get(CONF_FIREBASE_URL) != sync_url
                or entry.options.get(CONF_FIREBASE_TOKEN) != token):
                return
            job = response.get("job")
            if isinstance(job, dict):
                await _handle_job(hass, entry, session, endpoint, token, job)
        except asyncio.CancelledError:
            raise
        except (FirebaseRelayError, aiohttp.ClientError, TimeoutError) as err:
            _LOGGER.warning("Firebase chat relay unavailable (%s)", type(err).__name__)
            await asyncio.sleep(10)
        except Exception:
            _LOGGER.exception("Firebase chat relay loop failed unexpectedly; retrying")
            await asyncio.sleep(10)
