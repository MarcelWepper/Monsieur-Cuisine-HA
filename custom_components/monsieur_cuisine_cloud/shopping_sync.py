"""Two-way sync between the household shopping list and a Home Assistant to-do list (Bring! etc.).

The to-do list has no change times, so each side is compared with what both had at the last run:
whoever changed since then wins, removals included. Only entries that both sides already shared are
ever removed; a list that was never linked, or an app record that is missing altogether, removes nothing.
"""
from __future__ import annotations

from typing import Any

from homeassistant.core import HomeAssistant
from homeassistant.helpers import entity_registry as er

from .const import DOMAIN
from .kitchen_store import KitchenStore, _now_ms

_DONE = "completed"


def _amount(item: dict[str, Any]) -> str:
    return " ".join(str(item.get(key) or "").strip() for key in ("amount", "unit")).strip()


def _name(value: Any) -> str:
    return str(value or "").strip().casefold()


def usable(hass: HomeAssistant, target: str | None) -> bool:
    """A foreign to-do list that can be read right now."""
    if not target:
        return False
    registered = er.async_get(hass).async_get(target)
    if registered is not None and registered.platform == DOMAIN:
        return False  # our own list already is the household list
    state = hass.states.get(target)
    return state is not None and state.state not in ("unavailable", "unknown")


async def _call(hass: HomeAssistant, target: str, service: str, **data: Any) -> None:
    await hass.services.async_call("todo", service, {"entity_id": target, **data}, blocking=True)


async def _read(hass: HomeAssistant, target: str) -> list[dict[str, Any]]:
    answer: Any = await hass.services.async_call(
        "todo", "get_items", {"entity_id": target}, blocking=True, return_response=True)
    return list(answer[target]["items"])


async def sync_shopping(hass: HomeAssistant, store: KitchenStore, target: str) -> int:
    """Bring both lists up to date; returns how many household entries changed."""
    remote = await _read(hass, target)
    async with store._lock:
        data = await store._ensure()
        state = data.get("todo_sync")
        if not isinstance(state, dict) or state.get("target") != target:
            state = data["todo_sync"] = {"target": target, "links": {}, "skipped": {}}
        links: dict[str, dict[str, Any]] = state["links"]
        skipped: dict[str, bool] = state["skipped"]
        items: dict[str, dict[str, Any]] = data["shopping"]
        by_uid = {str(row["uid"]): row for row in remote if row.get("uid")}
        changed = 0

        def touch(item: dict[str, Any], **fields: Any) -> None:
            nonlocal changed
            item.update(fields, updatedAtMs=_now_ms())
            changed += 1

        for key, link in list(links.items()):
            item, row = items.get(key), by_uid.get(link["uid"])
            if row is None:  # removed over there
                if item and not item.get("deleted"):
                    touch(item, deleted=True)
                del links[key]
                continue
            done, text = row.get("status") == _DONE, str(row.get("description") or "")
            if not item:  # our record is gone without a deletion: follow it no longer, remove nothing
                skipped[link["uid"]] = done
                del links[key]
                continue
            if item.get("deleted"):
                if link["done"] and not done:  # put on the list again over there: that is newer
                    touch(item, deleted=False, checked=False)
                    link["done"] = False
                else:
                    await _call(hass, target, "remove_item", item=[link["uid"]])
                    del by_uid[link["uid"]]
                    remote = [r for r in remote if r.get("uid") != link["uid"]]
                    del links[key]
                    continue
            mine, my_text = bool(item.get("checked")), _amount(item)
            if mine != link["done"] and done == link["done"]:
                await _call(hass, target, "update_item", item=link["uid"],
                            status=_DONE if mine else "needs_action")
                done = mine
            elif done != mine:
                touch(item, checked=done)
            if my_text != link["mine"] and text == link["text"]:
                await _call(hass, target, "update_item", item=link["uid"], description=my_text or None)
                text = my_text
            elif text != link["text"]:
                touch(item, amount=text[:40], unit="")
            link.update(done=done, text=text, mine=_amount(item))

        taken = {link["uid"] for link in links.values()}
        busy = {_name(by_uid[uid].get("summary")) for uid in taken}
        new: list[dict[str, Any]] = []
        for key, item in items.items():
            name = _name(item.get("name"))
            if key in links or item.get("deleted") or item.get("checked") or not name or name in busy:
                continue  # a second entry of the same name waits until the two are merged
            busy.add(name)
            same = sorted((r for r in remote if _name(r.get("summary")) == name and r.get("uid") not in taken),
                          key=lambda r: r.get("status") == _DONE)
            if same:
                uid = str(same[0]["uid"])
                if same[0].get("status") == _DONE:
                    await _call(hass, target, "update_item", item=uid, status="needs_action")
                text = str(same[0].get("description") or "")
                if _amount(item):
                    await _call(hass, target, "update_item", item=uid, description=_amount(item))
                    text = _amount(item)
                links[key] = {"uid": uid, "done": False, "text": text, "mine": _amount(item)}
                taken.add(uid)
                skipped.pop(uid, None)
            else:
                extra = {"description": _amount(item)} if _amount(item) else {}
                await _call(hass, target, "add_item", item=str(item["name"]), **extra)
                new.append({"key": key, "name": name, "text": _amount(item)})
        if new:  # the list only tells the ids of new entries when read again
            remote = await _read(hass, target)
            for entry in new:
                row = next((r for r in remote if _name(r.get("summary")) == entry["name"]
                            and r.get("uid") not in taken and r.get("status") != _DONE), None)
                if row:
                    taken.add(str(row["uid"]))
                    links[entry["key"]] = {"uid": str(row["uid"]), "done": False,
                                           "text": str(row.get("description") or ""), "mine": entry["text"]}

        for uid, row in by_uid.items():
            done = row.get("status") == _DONE
            if uid in taken:
                continue
            if uid in skipped:
                if done or not skipped[uid]:
                    skipped[uid] = done
                    continue
                del skipped[uid]  # ticked off before, on the list again now
            if done:
                continue  # what was bought long ago stays over there
            key = f"todo-{uid}"[:120]
            text = str(row.get("description") or "")
            items[key] = {"id": key, "name": str(row.get("summary") or "")[:200], "amount": text[:40], "unit": "",
                          "checked": False, "source": "ha", "deleted": False, "updatedAtMs": _now_ms()}
            links[key] = {"uid": uid, "done": False, "text": text, "mine": text[:40]}
            changed += 1
        for uid in [u for u in skipped if u not in by_uid]:
            del skipped[uid]
        await store._save()
        return changed
