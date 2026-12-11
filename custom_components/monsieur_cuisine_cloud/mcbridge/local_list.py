"""Put the ingredients of chosen recipes on a Home Assistant to-do list.

Pure data logic without Home Assistant. Equal ingredients of several recipes
become one line. Each line remembers in its description which recipes it counts,
so adding a recipe twice does not double the amount.
"""
from __future__ import annotations

from dataclasses import dataclass, field
import re

from .account import AISLE_ORDER, aisle
from .payload import plain

MARKER = "monsieur-cuisine-recipe"
_FIELD = re.compile(rf"^{MARKER}-(?P<name>key|amount|ids):(?P<value>[^\n]*)$", re.MULTILINE)


def _text(value) -> str:
    if isinstance(value, dict):
        value = value.get("name") or value.get("title")
    return "" if value in (None, "") else " ".join(plain(str(value)).split())


def ingredients_of(size: dict) -> list[tuple[str, str, str]]:
    """(amount, unit, name) of every ingredient row in a serving size.

    Catalogue recipes list them in ``ingredients`` and use ``ingredientGroups`` for
    headings only; own recipes keep the rows inside the groups.
    """
    def rows(node) -> list[tuple[str, str, str]]:
        if isinstance(node, list):
            return [row for item in node for row in rows(item)]
        if not isinstance(node, dict):
            return []
        if "ingredients" in node:
            return rows(node["ingredients"])
        if not any(key in node for key in ("amount", "unit", "systemIngredientId", "ingredient")):
            return []
        name = _text(node.get("name") or node.get("title") or node.get("ingredient"))
        return [(_text(node.get("amount")), _text(node.get("unit")), name)] if name else []

    size = size or {}
    return rows(size.get("ingredients")) or rows(size.get("ingredientGroups"))


_AMOUNT = re.compile(r"^(?P<amount>\d+(?:[.,/]\d+)?)\s*(?P<unit>(?:kg|g|ml|cl|l|El|EL|Tl|TL|P\.|Pck\.|Prisen?|Msp\.|Bund|Dosen?|Zehen?)(?=\s))?\s*(?P<name>\S.*)$")
_STOP = re.compile(r"\s+(?:abwiegen|einwiegen|schälen|waschen|putzen|halbieren|dazugeben|zugeben|hinzugeben|hinzufügen|zufügen|mit einem|in den|in die|in einen|in einer|zu den|geben)\b|[,;:]|(?<!P)(?<!Msp)(?<!Pck)\.(?:\s|$)")


def lines_from_steps(size: dict) -> list[tuple[str, str, str]]:
    """A fallback for recipes without a readable ingredient list: amounts named in the steps."""
    rows = []
    for step in (size or {}).get("steps") or []:
        text = _text(step.get("description") or step.get("title"))
        weighed = (step.get("deviceSetting") or {}).get("mode") == "scale" or step.get("mode") == "scale"
        if not (weighed or "geben" in text):
            continue
        for part in re.split(r"\s+und\s+(?=\d)", text):
            stop = _STOP.search(part)
            line = (part[:stop.start()] if stop else part).strip()
            found = _AMOUNT.match(line)
            if found:
                rows.append((found["amount"], found["unit"] or "", found["name"]))
            elif weighed and line:
                rows.append(("", "", line))
    return rows


# How a thing is cut or tempered does not change what to buy.
_PREPARATION = re.compile(r",\s*(?:in (?:Stücken|Ringen|Scheiben|Würfeln|Streifen)|halbiert|geviertelt|gewürfelt|gehackt|"
                          r"geschält|gewaschen|kalt|heiß|warm|weich|zimmerwarm|flüssig|frisch)\b", re.IGNORECASE)
_NOTE = re.compile(r"\s*\((?:für |Größe |Type |\d+\s*(?:g|kg|ml|l)\b)[^)]*\)", re.IGNORECASE)
_SAME = {"ei": "Eier", "eier": "Eier", "weizenmehl": "Mehl", "zwiebel": "Zwiebeln"}


def product(name: str) -> str:
    """The name of what is bought, so that one product gets one line."""
    clean = _PREPARATION.sub("", _NOTE.sub("", name)).strip(" ,") or name
    return _SAME.get(clean.casefold(), clean)


def _number(text: str) -> float | None:
    try:
        if "/" in text:
            top, bottom = text.split("/", 1)
            return float(top) / float(bottom)
        return float(text.replace(",", "."))
    except (ValueError, ZeroDivisionError):
        return None


def _format(number: float) -> str:
    return f"{number:.2f}".rstrip("0").rstrip(".").replace(".", ",")


# Amounts are added in grams and millilitres and shown in kilograms or litres from 1000 on.
_LARGE = {"kg": "g", "l": "ml"}


def _shown(total: float, unit: str) -> tuple[str, str]:
    large = next((big for big, small in _LARGE.items() if small == unit.casefold()), None)
    return (_format(total / 1000), large) if large and total >= 1000 else (_format(total), unit)


@dataclass
class LocalPlan:
    add: list[dict] = field(default_factory=list)     # {summary, description}
    update: list[dict] = field(default_factory=list)  # {uid, summary, description}
    unchanged: int = 0


def plan_local(account: str, recipes: list[tuple[int, str, list[tuple[str, str, str]]]],
               existing: list[dict]) -> LocalPlan:
    """``recipes`` are (id, title, rows); ``existing`` is what ``todo.get_items`` returns."""
    mine: dict[str, tuple[dict, dict]] = {}
    for item in existing:
        fields = {m["name"]: m["value"] for m in _FIELD.finditer(item.get("description") or "")}
        if item.get("status") != "completed" and fields.get("key", "").startswith(account + ":"):
            mine[fields["key"]] = (item, fields)

    wanted: dict[str, dict] = {}
    for recipe_id, title, rows in recipes:
        for amount, unit, name in rows:
            # A heading such as "AUSSERDEM" is not something to buy.
            if not amount and not unit and name.isupper():
                continue
            name = product(name)
            number = _number(amount) if amount else None
            if number is not None and unit.casefold() in _LARGE:
                number, unit = number * 1000, _LARGE[unit.casefold()]
            # Amounts that are not numbers cannot be added up and stay on their own line.
            kind = unit.casefold() if number is not None else f"{amount} {unit}".strip().casefold()
            key = f"{account}:{kind}|{name.casefold()}".replace("\n", " ")
            entry = wanted.setdefault(key, {"unit": unit, "name": name, "amount": amount, "parts": {}})
            known = entry["parts"].get(recipe_id, (0.0 if number is not None else None, title))[0]
            entry["parts"][recipe_id] = (None if number is None else known + number, title)

    plan = LocalPlan()
    for key, entry in sorted(wanted.items(), key=lambda pair: (
            AISLE_ORDER.index(aisle(None, pair[1]["name"])), pair[1]["name"].casefold())):
        item, fields = mine.get(key, (None, {}))
        ids = [value for value in fields.get("ids", "").split(",") if value]
        new = {recipe_id: part for recipe_id, part in entry["parts"].items() if str(recipe_id) not in ids}
        if not new:
            plan.unchanged += 1
            continue
        numbers = [number for number, _ in new.values() if number is not None]
        total = sum(numbers) + (_number(fields.get("amount", "")) or 0) if numbers else None
        amount = _format(total) if total is not None else entry["amount"]
        shown, unit = _shown(total, entry["unit"]) if total is not None else (amount, entry["unit"])
        summary = " ".join(part for part in (shown, unit, entry["name"]) if part)
        titles = (item.get("description") or "").split("\n")[0].split(" · ") if item else []
        titles = list(dict.fromkeys([*filter(None, titles), *(title for _, title in new.values())]))
        description = "\n".join((
            " · ".join(titles), f"{MARKER}-key:{key}",
            f"{MARKER}-amount:{amount if total is not None else ''}",
            f"{MARKER}-ids:{','.join([*ids, *map(str, new)])}"))
        if item is None:
            plan.add.append({"summary": summary, "description": description})
        else:
            plan.update.append({"uid": item["uid"], "summary": summary, "description": description})
    return plan
