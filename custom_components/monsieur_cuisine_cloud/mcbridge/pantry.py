"""Match available pantry/fridge ingredients against a recipe library.

Pure Python (no Home Assistant dependency): normalizes German and English
ingredient names, ignores household staples (salt, pepper, oil, water, dried
spices) using ``aisle()``, and ranks recipes by fewest missing ingredients.
"""
from __future__ import annotations

import re
from typing import Any

from .account import aisle, search_key
from .local_list import ingredients_of
from .payload import plain
from .steps import portionsgroesse_waehlen

_PAREN = re.compile(r"\([^)]*\)")
_NON_WORD = re.compile(r"[^a-z0-9\s]+")
_NOISE = frozenset({
    # Common German/English prep/form modifiers that shouldn't block matching
    "frisch", "frische", "frischer", "frisches", "frischen",
    "klein", "kleine", "kleiner", "gross", "grosse", "großer",
    "mittelgross", "mittelgrosse", "bio", "tk", "tiefgekuhlt", "getrocknet",
    "gehackt", "gewurfelt", "gerieben", "geschnitten", "fein", "grob",
    "etwas", "ca", "oder", "und", "mit", "ohne", "zum", "zur", "fur",
    "fresh", "dried", "chopped", "diced", "sliced", "grated", "frozen",
    "large", "small", "medium", "ground", "whole", "organic", "raw",
})


def _stem(token: str) -> str:
    """Light suffix stripping so 'Tomaten' matches 'Tomate' and 'Zwiebeln' matches 'Zwiebel'."""
    if len(token) > 5 and token.endswith("en"):
        return token[:-2]
    if len(token) > 4 and token.endswith(("n", "s", "e")):
        return token[:-1]
    return token


def normalize_ingredient(name: str) -> str:
    """Canonical lowercase key for matching one ingredient name."""
    cleaned = _PAREN.sub(" ", plain(name))
    cleaned = search_key(cleaned)
    cleaned = _NON_WORD.sub(" ", cleaned)
    tokens = [_stem(tok) for tok in cleaned.split() if tok and tok not in _NOISE]
    return " ".join(tokens)


def parse_have(raw: str | list[str]) -> list[str]:
    """Split user-provided ingredients (comma/newline/semicolon or list) into normalized terms."""
    parts = [p for item in raw for p in re.split(r"[,;\n]+", str(item))] if isinstance(raw, list) else re.split(r"[,;\n]+", str(raw or ""))
    out: list[str] = []
    seen: set[str] = set()
    for part in parts:
        norm = normalize_ingredient(part)
        if norm and norm not in seen:
            seen.add(norm)
            out.append(norm)
    return out


def _matches_have(ingredient_norm: str, have: list[str]) -> bool:
    if not ingredient_norm:
        return False
    ing_tokens = set(ingredient_norm.split())
    for needle in have:
        if needle == ingredient_norm or needle in ingredient_norm or ingredient_norm in needle:
            return True
        needle_tokens = set(needle.split())
        if needle_tokens and needle_tokens.issubset(ing_tokens):
            return True
    return False


def extract_ingredients(recipe: dict[str, Any]) -> list[dict[str, Any]]:
    """Extract normalized ingredient rows from a full MC recipe dict."""
    size = portionsgroesse_waehlen(recipe, None) or {}
    rows = ingredients_of(size)
    out: list[dict[str, Any]] = []
    seen: set[str] = set()
    for amount, unit, name in rows:
        label = " ".join(part for part in (amount, unit, name) if part)
        norm = normalize_ingredient(name)
        if not norm or norm in seen:
            continue
        seen.add(norm)
        out.append({
            "name": name,
            "amount": amount,
            "unit": unit,
            "label": label,
            "norm": norm,
            "staple": aisle(None, name) == "staples",
        })
    return out


def match_recipes(
    indexed: list[dict[str, Any]],
    have: list[str],
    *,
    max_missing: int = 10,
    limit: int = 20,
) -> list[dict[str, Any]]:
    """Rank indexed recipes by how well they match the available ingredients."""
    if not have:
        return []
    results: list[dict[str, Any]] = []
    for rec in indexed:
        ingredients = rec.get("ingredients") or []
        non_staples = [ing for ing in ingredients if not ing.get("staple")]
        if not non_staples:
            continue
        matched: list[str] = []
        missing: list[dict[str, str]] = []
        for ing in non_staples:
            norm = ing.get("norm") or normalize_ingredient(ing.get("name", ""))
            if _matches_have(norm, have):
                matched.append(ing.get("name") or ing.get("label") or "")
            else:
                missing.append({
                    "name": ing.get("name") or "",
                    "amount": ing.get("amount") or "",
                    "unit": ing.get("unit") or "",
                    "label": ing.get("label") or ing.get("name") or "",
                })
        if not matched or len(missing) > max_missing:
            continue
        total = len(non_staples)
        results.append({
            "id": rec.get("id"),
            "title": rec.get("title") or "",
            "image": rec.get("image"),
            "duration": rec.get("duration"),
            "serving": rec.get("serving"),
            "unit": rec.get("unit"),
            "source": rec.get("source") or "own",
            "matched_count": len(matched),
            "total_count": total,
            "ratio": round(len(matched) / total, 2),
            "matched": matched,
            "missing": missing,
        })
    results.sort(key=lambda r: (len(r["missing"]), -r["matched_count"], -r["ratio"], search_key(r["title"])))
    return results[:limit]
