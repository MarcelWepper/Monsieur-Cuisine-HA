"""Put the ingredients of chosen recipes on a Home Assistant to-do list.

Pure data logic without Home Assistant. Equal ingredients of several recipes
become one line. Each line remembers in its description which recipes it counts,
so adding a recipe twice does not double the amount.
"""
from __future__ import annotations

from typing import Any

from dataclasses import dataclass, field
import json
from pathlib import Path
import re

from .account import AISLE_ORDER, aisle
from .payload import plain

MARKER = "monsieur-cuisine-recipe"
_FIELD = re.compile(rf"^{MARKER}-(?P<name>key|amount|ids):(?P<value>[^\n]*)$", re.MULTILINE)


def _text(value: Any) -> str:
    if isinstance(value, dict):
        value = value.get("name") or value.get("title")
    return "" if value in (None, "") else " ".join(plain(str(value)).split())


def ingredients_of(size: dict[str, Any]) -> list[tuple[str, str, str]]:
    """(amount, unit, name) of every ingredient row in a serving size.

    Catalogue recipes list them in ``ingredients`` and use ``ingredientGroups`` for
    headings only; own recipes keep the rows inside the groups.
    """
    def rows(node: Any) -> list[tuple[str, str, str]]:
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


def lines_from_steps(size: dict[str, Any]) -> list[tuple[str, str, str]]:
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


def scale_rows(rows: list[tuple[str, str, str]], factor: float) -> list[tuple[str, str, str]]:
    """Multiply the amounts of ingredient rows; text such as "nach Geschmack" stays as it is."""
    if factor == 1:
        return rows
    scaled = []
    for amount, unit, name in rows:
        number = _number(amount) if amount else None
        scaled.append((_format(number * factor) if number is not None else amount, unit, name))
    return scaled


# Amounts are added in grams and millilitres and shown in kilograms or litres from 1000 on.
_LARGE = {"kg": "g", "l": "ml"}


def _shown(total: float, unit: str) -> tuple[str, str]:
    large = next((big for big, small in _LARGE.items() if small == unit.casefold()), None)
    return (_format(total / 1000), large) if large and total >= 1000 else (_format(total), unit)


@dataclass
class LocalPlan:
    add: list[dict[str, Any]] = field(default_factory=list)     # {summary, description}
    update: list[dict[str, Any]] = field(default_factory=list)  # {uid, summary, description}
    unchanged: int = 0


def plan_local(account: str, recipes: list[tuple[int, str, list[tuple[str, str, str]]]],
               existing: list[dict[str, Any]]) -> LocalPlan:
    """``recipes`` are (id, title, rows); ``existing`` is what ``todo.get_items`` returns."""
    mine: dict[str, tuple[dict[str, Any], dict[str, Any]]] = {}
    for item in existing:
        fields = {m["name"]: m["value"] for m in _FIELD.finditer(item.get("description") or "")}
        if item.get("status") != "completed" and fields.get("key", "").startswith(account + ":"):
            mine[fields["key"]] = (item, fields)

    wanted: dict[str, dict[str, Any]] = {}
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
        current, fields = mine.get(key) or (None, {})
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
        titles = (current.get("description") or "").split("\n")[0].split(" · ") if current else []
        titles = list(dict.fromkeys([*filter(None, titles), *(title for _, title in new.values())]))
        description = "\n".join((
            " · ".join(titles), f"{MARKER}-key:{key}",
            f"{MARKER}-amount:{amount if total is not None else ''}",
            f"{MARKER}-ids:{','.join([*ids, *map(str, new)])}"))
        if current is None:
            plan.add.append({"summary": summary, "description": description})
        else:
            plan.update.append({"uid": current["uid"], "summary": summary, "description": description})
    return plan


# Bring!'s German article names (public list web.getbring.com/locale/articles.de-DE.json, read
# 2026-12-11), lower-case name → shown name. Only these land in a supermarket section.
# Read on first use, not at import: Home Assistant imports this inside its event loop.
_BRING: dict[str, str] = {}


def load_bring_articles() -> dict[str, str]:
    """Read the article list once (a file read: Home Assistant calls it in an executor)."""
    if not _BRING:
        _BRING.update(json.loads((Path(__file__).parent / "bring_articles_de.json").read_text(encoding="utf-8")))
    return _BRING
# Recipe words that are a different Bring! article (checked live on 2026-12-11).
_BRING_ALIAS = {
    "eigelb": "Eier", "eiweiß": "Eier", "eiweiss": "Eier", "ei": "Eier",
    "knoblauchzehe": "Knoblauch", "knoblauchzehen": "Knoblauch",
    "orzo": "Nudeln", "kritharaki": "Nudeln", "penne": "Nudeln", "fusilli": "Nudeln", "farfalle": "Nudeln",
    "rigatoni": "Nudeln", "makkaroni": "Nudeln", "tagliatelle": "Nudeln", "bandnudeln": "Nudeln",
    "stückige tomaten": "Dosentomaten", "passierte tomaten": "Dosentomaten", "gehackte tomaten": "Dosentomaten",
    "geschälte tomaten": "Dosentomaten",
    "vanillepuddingpulver": "Pudding", "puddingpulver": "Pudding",
    "zitronensaft": "Zitrone", "limettensaft": "Limetten",
    "pflanzenöl": "Öl", "rapsöl": "Öl", "sonnenblumenöl": "Öl", "speiseöl": "Öl",
    "möhren": "Karotten", "möhre": "Karotten",
    "blanchierte mandeln": "Mandeln", "gemahlene mandeln": "Mandeln",
    # Chilled, not dry pasta: keep it apart.
    "schupfnudeln": "Schupfnudeln",
}


def bring_name(name: str) -> str:
    """The Bring! article for an ingredient, or its plain name when Bring! has none."""
    load_bring_articles()
    base = re.sub(r"\s*\([^)]*\)", "", product(name)).split(",")[0]
    base = re.split(r"\s+oder\s+", base)[0].strip() or name
    key = base.casefold()
    if key in _BRING_ALIAS:
        return _BRING_ALIAS[key]
    if key in _BRING:
        return _BRING[key]
    # German compounds name their kind last: Babyspinat → Spinat, Gemüsebrühe → Brühe.
    suffixes = [known for known in _BRING if len(known) >= 4 and " " not in known and key.endswith(known)]
    if suffixes:
        return _BRING[max(suffixes, key=len)]
    last = key.split()[-1]
    return _BRING.get(last) or _BRING_ALIAS.get(last) or base


def plan_compact(recipes: list[tuple[int, str, list[tuple[str, str, str]]]], existing: list[dict[str, Any]],
                 ledger: dict[str, Any]) -> tuple[LocalPlan, dict[str, Any]]:
    """The same for lists that show the description as the amount, such as Bring!.

    The item is the plain product name ("Mehl") and the description only the amount
    ("1,08 kg"), so that the app recognises the product. What was counted is kept in
    ``ledger`` (product → unit → total and recipe ids) instead of the description; the
    returned ledger replaces it. A product ticked off or removed in the app starts afresh.
    """
    open_items = {(item.get("summary") or "").strip().casefold(): item for item in existing
                  if item.get("status") != "completed"}
    wanted: dict[str, dict[str, Any]] = {}
    for recipe_id, _title, rows in recipes:
        for amount, unit, name in rows:
            if not amount and not unit and name.isupper():
                continue
            detail, name = product(name), bring_name(name)
            # What the recipe called it stays next to the amount when Bring! names it differently.
            detail = "" if detail.casefold() == name.casefold() else detail
            number = _number(amount) if amount else None
            if number is not None and unit.casefold() in _LARGE:
                number, unit = number * 1000, _LARGE[unit.casefold()]
            if unit.casefold() == "stück":
                unit = ""
            kind = unit.casefold() if number is not None else f"{amount} {unit}".strip().casefold()
            kind = f"{kind}|{detail.casefold()}"
            entry = wanted.setdefault(name.casefold(), {"name": name, "kinds": {}})
            part = entry["kinds"].setdefault(kind, {"unit": unit, "detail": detail,
                                                    "text": f"{amount} {unit}".strip(), "parts": {}})
            known = part["parts"].get(recipe_id, 0.0 if number is not None else None)
            part["parts"][recipe_id] = None if number is None else known + number

    plan, new_ledger = LocalPlan(), {}
    for name_key, entry in sorted(wanted.items(), key=lambda pair: (
            AISLE_ORDER.index(aisle(None, pair[1]["name"])), pair[0])):
        item = open_items.get(name_key)
        counted = (ledger.get(name_key) or {}) if item else {}
        kinds = {kind: dict(value) for kind, value in (counted.get("kinds") or {}).items()}
        changed = False
        for kind, part in entry["kinds"].items():
            done = kinds.setdefault(kind, {"unit": part["unit"], "detail": part["detail"], "text": part["text"],
                                           "total": None, "ids": []})
            new = {rid: number for rid, number in part["parts"].items() if rid not in done["ids"]}
            if not new:
                continue
            changed = True
            numbers = [number for number in new.values() if number is not None]
            if numbers:
                done["total"] = (done.get("total") or 0) + sum(numbers)
            elif not done.get("total"):
                # Amounts that are not numbers ("etwas") are listed once per recipe.
                done["text"] = " + ".join(filter(None, [done["text"] if done["ids"] else "", *[part["text"]] * len(new)]))
            done["ids"] = [*done["ids"], *new]
        # Something typed in the app by hand stays in front of what the recipes add.
        manual = counted.get("manual", (item.get("description") or "").strip() if item and not counted else "")
        new_ledger[name_key] = {"kinds": kinds, "manual": manual}
        if not changed:
            plan.unchanged += 1
            continue
        shown = [" ".join(filter(None, [*(_shown(value["total"], value["unit"]) if value.get("total") is not None
                                          else [value["text"]]), value.get("detail", "")]))
                 for value in kinds.values()]
        description = " + ".join(filter(None, [manual, *shown]))
        if item is None:
            plan.add.append({"summary": entry["name"], "description": description})
        else:
            plan.update.append({"uid": item["uid"], "summary": item["summary"], "description": description})
    # Products still open in the app keep their count for the next recipe.
    for name_key, value in ledger.items():
        if name_key not in new_ledger and name_key in open_items:
            new_ledger[name_key] = value
    return plan, new_ledger
