"""Chats with a conversation agent in the recipe panel's Cooking bot tab.

Every Home Assistant user has their own chats, kept in a store on the server so that the phone and
the computer show the same ones. Home Assistant forgets a conversation after five minutes; when a
chat continues later, its recent messages go to the agent as context.
"""
from __future__ import annotations

import asyncio
import re
import time
from typing import Any, cast

from homeassistant.core import Context, HomeAssistant
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.storage import Store
from homeassistant.util.ulid import ulid_now

from .const import DOMAIN

MAX_CHATS = 50
MAX_MESSAGES = 200
# Home Assistant keeps a conversation for 5 minutes; stay a little below.
FRESH_SECONDS = 4 * 60
HISTORY_MESSAGES = 20
HISTORY_CHARS = 6000
_DATA = f"{DOMAIN}_chats"
_WIENER_CHAT_STYLE = (
    "You are answering through the IHateCooking app as Wiener: warm, optimistic, and a little "
    "goofy, like a lovable dachshund who occasionally calls himself a Wursthirn. Vary your "
    "openings and phrasing; do not repeat the same stock answer or catchphrase from recent replies. "
    "Use brief, harmless self-deprecating humor only now and then. Keep recipe facts accurate, "
    "never invent details for a joke, and never make fun of the user."
)


_ChatStore = Store[dict[str, dict[str, dict[str, Any]]]]


def _store(hass: HomeAssistant) -> tuple[asyncio.Lock, _ChatStore]:
    if _DATA not in hass.data:
        hass.data[_DATA] = (asyncio.Lock(), Store(hass, 1, f"{DOMAIN}.chats", private=True, atomic_writes=True))
    return cast(tuple[asyncio.Lock, _ChatStore], hass.data[_DATA])


async def _load(hass: HomeAssistant) -> dict[str, dict[str, dict[str, Any]]]:
    return await _store(hass)[1].async_load() or {}


def _summary(chat: dict[str, Any]) -> dict[str, Any]:
    return {"id": chat["id"], "title": chat["title"], "agent_id": chat.get("agent_id"),
            "updated": chat["updated"], "count": len(chat["messages"])}


_ROLE_MARKER = re.compile(r"\b(user|you|assistant|system|human|ai)\s*:", re.IGNORECASE)


def _history_text(text: str) -> str:
    """One line without role markers, so a text cannot start a second speaker (H013)."""
    return _ROLE_MARKER.sub(lambda m: m.group(1) + " -", " ".join(text.split()))[:HISTORY_CHARS - 100]


def history_prompt(messages: list[dict[str, Any]]) -> str | None:
    """The earlier part of a chat, for an agent that no longer remembers it.

    Entries of a relay job come from outside: wrong types and unknown roles are ignored,
    each text becomes a single line and role markers inside it are neutralised.
    """
    usable = [m for m in messages if isinstance(m, dict) and m.get("role") in ("user", "assistant")
              and isinstance(m.get("text"), str) and m["text"].strip()]
    lines: list[str] = []
    size = 0
    for message in reversed(usable[-HISTORY_MESSAGES:]):
        line = f"{'User' if message['role'] == 'user' else 'You'}: {_history_text(message['text'])}"
        if size + len(line) > HISTORY_CHARS:
            break
        lines.insert(0, line)
        size += len(line)
    if not lines:
        return None
    return "This conversation continues an earlier chat. Its last messages were:\n" + "\n".join(lines)


async def _converse(*args: Any, **kwargs: Any) -> Any:
    from homeassistant.components.conversation import async_converse

    return await async_converse(*args, **kwargs)


async def chat_command(hass: HomeAssistant, user: Any, context: Context, msg: dict[str, Any]) -> Any:
    """chats, chat_get, chat_send, chat_rename and chat_delete for the signed-in user."""
    if user is None or getattr(user, "id", None) is None:
        raise HomeAssistantError(translation_domain=DOMAIN, translation_key="chat_needs_user")
    lock, store = _store(hass)
    action, chat_id = msg["action"], msg.get("chat_id")
    if action == "chats":
        mine = (await _load(hass)).get(user.id, {})
        return sorted((_summary(chat) for chat in mine.values()), key=lambda chat: chat["updated"], reverse=True)
    if action == "chat_get":
        chat = (await _load(hass)).get(user.id, {}).get(chat_id or "")
        if chat is None:
            raise HomeAssistantError(translation_domain=DOMAIN, translation_key="chat_not_found")
        return chat
    if action in ("chat_delete", "chat_rename"):
        async with lock:
            data = await _load(hass)
            mine = data.get(user.id, {})
            if chat_id not in mine:
                raise HomeAssistantError(translation_domain=DOMAIN, translation_key="chat_not_found")
            if action == "chat_delete":
                mine.pop(chat_id)
            else:
                mine[chat_id]["title"] = msg["name"]
            data[user.id] = mine
            await store.async_save(data)
        return {"done": True}
    # chat_send
    text = (msg.get("text") or "").strip()
    image_b64 = msg.get("image")
    if not text and not image_b64:
        raise HomeAssistantError(translation_domain=DOMAIN, translation_key="recipe_data_invalid")
    lang = msg.get("language") or hass.config.language or "en"
    is_de = str(lang).lower().startswith("de")
    display_text = f"📷 {text}" if (image_b64 and text) else (("📷 Foto" if is_de else "📷 Photo") if image_b64 else text)
    prompt_text = text or ("Schau dir das Foto an und hilf mir passend dazu." if is_de else "Look at this photo and help me with it.")
    if image_b64:
        from .pantry_index import analyze_chat_photo
        photo_summary = await analyze_chat_photo(hass, context, image_b64, user_text=text, language=str(lang))
        prompt_text = (
            f"{prompt_text}\n\n"
            f"[Photo analysis]\n{photo_summary}\n\n"
            "[Tool hint: If ingredients were detected, call find_recipes_by_ingredients with them; "
            "if a recipe or adaptation is requested, use search_recipes, get_recipe, save_recipe, "
            "add_to_shopping_list or add_to_weekly_planner as appropriate.]"
        )
    data = await _load(hass)
    chat = data.get(user.id, {}).get(chat_id or "")
    if chat_id and chat is None and not msg.get("create_if_missing"):
        raise HomeAssistantError(translation_domain=DOMAIN, translation_key="chat_not_found")
    now = time.time()
    if chat is None:
        chat = {"id": chat_id or ulid_now(), "title": " ".join(display_text.split())[:60], "agent_id": msg.get("agent_id"),
                "conversation_id": None, "updated": now, "messages": []}
    agent_id = msg.get("agent_id") or chat.get("agent_id")
    fresh = chat["conversation_id"] and now - chat["updated"] < FRESH_SECONDS and agent_id == chat.get("agent_id")
    extra_history = None if fresh else history_prompt(chat["messages"])
    if not fresh and not extra_history and isinstance(msg.get("history"), list):
        extra_history = history_prompt(msg["history"])
    extra_prompts = [extra_history, _WIENER_CHAT_STYLE] if str(user.id).startswith("firebase:") else [extra_history]
    if msg.get("detective_mode"):
        extra_prompts.append(
            "Answer as Spür-Wiener, Wiener's careful food detective. Be curious and methodical, "
            "but warm. Never claim food is safe from a description alone; ask about food type, "
            "storage, smell, texture and date when needed, and err on the side of discarding risky food. "
            "For substitutions, suggest practical alternatives and explain meaningful taste or texture changes."
        )
    extra_system_prompt = "\n\n".join(prompt for prompt in extra_prompts if prompt) or None
    try:
        result = await _converse(
            hass, prompt_text, chat["conversation_id"] if fresh else None, context,
            language=lang, agent_id=agent_id,
            extra_system_prompt=extra_system_prompt)
    except ValueError as err:  # unknown agent
        raise HomeAssistantError(translation_domain=DOMAIN, translation_key="chat_agent_missing") from err
    speech = (result.response.speech or {}).get("plain", {}).get("speech") or ""
    reply = {"role": "assistant", "text": speech, "at": time.time()}
    if result.response.response_type.value == "error":
        reply["error"] = True
    async with lock:
        data = await _load(hass)
        mine = data.setdefault(user.id, {})
        stored = mine.get(chat["id"], chat)
        stored["messages"] = (stored["messages"] + [{"role": "user", "text": display_text, "at": now}, reply])[-MAX_MESSAGES:]
        stored.update(conversation_id=result.conversation_id, agent_id=agent_id, updated=time.time())
        mine[stored["id"]] = stored
        if len(mine) > MAX_CHATS:
            for old in sorted(mine.values(), key=lambda item: item["updated"])[:len(mine) - MAX_CHATS]:
                mine.pop(old["id"])
        await store.async_save(data)
    return stored
