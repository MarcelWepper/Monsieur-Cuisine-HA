"""Long-poll chat relay for requests authenticated by the IHateCooking connector."""
from __future__ import annotations

import asyncio
import logging
from types import SimpleNamespace
from typing import Any
from urllib.parse import urlsplit, urlunsplit

import aiohttp
from homeassistant.core import Context, HomeAssistant
from homeassistant.helpers.aiohttp_client import async_get_clientsession

from .chat import chat_command
from .const import CONF_CHAT_AGENT, CONF_FIREBASE_TOKEN, CONF_FIREBASE_URL
from .runtime import McConfigEntry

_LOGGER = logging.getLogger(__name__)
_POLL_WAIT_MS = 25_000
_TIMEOUT = aiohttp.ClientTimeout(total=35)


class FirebaseRelayError(Exception):
    """Raised when the HA chat relay endpoint rejects or fails a request."""


def relay_url_from_sync_url(sync_url: str) -> str:
    """Map the configured haSyncDelta endpoint to its matching chat relay."""
    parsed = urlsplit((sync_url or "").strip())
    if parsed.scheme != "https" or not parsed.netloc or not parsed.path.rstrip("/").endswith("/haSyncDelta"):
        raise ValueError("Firebase sync URL must end in /haSyncDelta")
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


async def _handle_job(
    hass: HomeAssistant,
    entry: McConfigEntry,
    session: aiohttp.ClientSession,
    endpoint: str,
    token: str,
    job: dict[str, Any],
) -> None:
    job_id = job.get("id")
    try:
        uid = job.get("uid")
        message = job.get("message")
        chat_id = job.get("chatId")
        if not all(isinstance(value, str) and value for value in (job_id, uid, message, chat_id)):
            raise FirebaseRelayError("Chat relay job is missing required fields")

        # Firebase has already limited relay jobs to household owners and editors. App UIDs
        # are not Home Assistant users, so the trusted connector executes with system context.
        chat = await chat_command(
            hass,
            SimpleNamespace(id=f"firebase:{uid}"),
            Context(),
            {
                "action": "chat_send",
                "chat_id": chat_id,
                "create_if_missing": True,
                "text": message,
                "history": job.get("history", []),
                "language": job.get("language") or hass.config.language or "en",
                "agent_id": entry.options.get(CONF_CHAT_AGENT),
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
            from .cooking_panel import is_cooking

            response = await _post(
                session,
                endpoint,
                token,
                {
                    "action": "poll",
                    "waitMs": _POLL_WAIT_MS,
                    "cookingActive": is_cooking(hass),
                },
            )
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
