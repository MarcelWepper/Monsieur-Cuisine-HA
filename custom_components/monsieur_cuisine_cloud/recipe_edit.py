"""Create, read and save own recipes for the panel's four-step editor."""
from __future__ import annotations

from dataclasses import asdict
from typing import Any

import aiohttp
import voluptuous as vol
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError

from .const import DOMAIN
from .mcbridge.client import McApiError, McClient
from .mcbridge.cover import default_cover, jpeg_bytes
from .mcbridge.models import (CATEGORIES_DE, CATEGORIES_EN, COMPLEXITY_DE, COMPLEXITY_EN, MAX_SPEED, MAX_TITLE,
                              Ingredient, IngredientGroup, MachineSetting, Recipe, Step)
from .mcbridge.payload import STATUS_DRAFT, STATUS_PRIVATE, build_payload, recipe_from_api
from .mcbridge.translator import map_ingredient, split_amounts


def _text(limit: int, minimum: int = 0) -> vol.All:
    return vol.All(str, vol.Length(min=minimum, max=limit))


def _number(maximum: int, minimum: int = 0) -> vol.All:
    return vol.All(vol.Coerce(int), vol.Range(min=minimum, max=maximum))


SETTING = vol.Schema({
    vol.Required("mode"): _text(40, 1), vol.Optional("time_s", default=0): _number(86400),
    vol.Optional("temperature", default=0): _number(250), vol.Optional("speed", default=0): _number(MAX_SPEED),
    vol.Optional("weight", default=0): _number(10000), vol.Optional("clockwise", default=True): bool,
})
RECIPE = vol.Schema({
    vol.Required("title"): _text(MAX_TITLE, 1), vol.Optional("description", default=""): _text(2000),
    vol.Required("servings"): _number(99, 1), vol.Optional("serving_unit", default=""): _text(60),
    vol.Required("preparation_min"): _number(10000), vol.Required("ready_in_min"): _number(10000),
    vol.Required("groups"): vol.All([{
        vol.Optional("name", default=""): _text(120),
        vol.Required("ingredients"): vol.All([{
            vol.Required("name"): _text(200, 1), vol.Optional("amount", default=""): _text(30),
            vol.Optional("unit", default=""): _text(40)}], vol.Length(max=150)),
    }], vol.Length(max=30)),
    vol.Required("steps"): vol.All([{
        vol.Optional("title", default=""): _text(200), vol.Optional("description", default=""): _text(2000),
        vol.Optional("setting", default=None): vol.Any(None, SETTING),
    }], vol.Length(max=80)),
    vol.Optional("complexity_id"): vol.Coerce(int),
    vol.Optional("category_ids"): vol.All([vol.Coerce(int)], vol.Length(max=10)),
})

# The units the manufacturer's editor stores; kg, ml and l are converted on saving.
UNITS_DE = ("g", "El", "Tl", "Prise", "Prisen", "Msp.", "Stück")
UNITS_EN = ("g", "tbsp", "tsp", "pinch", "pinches", "punnet", "punnets")


def options(language: str | None) -> dict[str, Any]:
    """Choices of the editor; the identifiers differ per catalogue language."""
    english = str(language or "").startswith("en")
    levels = COMPLEXITY_EN if english else COMPLEXITY_DE
    names = CATEGORIES_EN if english else CATEGORIES_DE
    return {
        "difficulties": [{"id": value, "name": key.capitalize()} for key, value in levels.items()],
        "categories": [{"id": value, "name": " ".join(word[:1].upper() + word[1:] for word in key.split())}
                       for key, value in names.items()],
        "units": [*(UNITS_EN if english else UNITS_DE), "kg", "ml", "l"],
    }


def _ingredient(item: dict[str, Any], language: str) -> Ingredient:
    amount = item["amount"].strip()
    if amount.count(",") == 1 and amount.replace(",", "").isdigit():
        amount = amount.replace(",", ".")
    known = UNITS_EN if language.startswith("en") else UNITS_DE
    if item["unit"] and item["unit"] not in known:
        return map_ingredient(item["name"], amount, item["unit"], language=language)
    return Ingredient(name=item["name"], amount=amount, unit=item["unit"])


def apply(recipe: Recipe, data: dict[str, Any]) -> Recipe:
    """Put the editor's fields on a recipe; fields it did not send stay as they are."""
    for key in ("title", "description", "servings", "serving_unit", "preparation_min", "ready_in_min"):
        setattr(recipe, key, data[key])
    for key in ("complexity_id", "category_ids"):
        if key in data:
            offered = {row["id"] for row in options(recipe.language)["difficulties" if key == "complexity_id" else "categories"]}
            # Keep identifiers the recipe already had, refuse unknown new ones.
            kept = {recipe.complexity_id} if key == "complexity_id" else set(recipe.category_ids)
            chosen = [data[key]] if key == "complexity_id" else data[key]
            if any(value not in offered | kept for value in chosen):
                raise vol.Invalid(key)
            setattr(recipe, key, data[key])
    default_group = "Ingredients" if recipe.language.startswith("en") else "Zutaten"
    recipe.groups = [IngredientGroup(name=group["name"] or default_group,
                                     ingredients=[_ingredient(i, recipe.language) for i in group["ingredients"]])
                     for group in data["groups"]]
    # The appliance shows both lines of a step, so neither stays empty.
    recipe.steps = [Step(title=step["title"] or step["description"][:80],
                         description=step["description"] or step["title"],
                         setting=MachineSetting(**step["setting"]) if step["setting"] else None)
                    for step in data["steps"]]
    return recipe


def _check_private(recipe: Recipe) -> None:
    """The manufacturer refuses a private recipe that is missing one of these."""
    if recipe.preparation_min < 1 or recipe.ready_in_min < 1:
        raise HomeAssistantError(translation_domain=DOMAIN, translation_key="recipe_times_required")
    if not recipe.steps or not any(group.ingredients for group in recipe.groups):
        raise HomeAssistantError(translation_domain=DOMAIN, translation_key="private_needs_content")


def _images(msg: dict[str, Any]) -> dict[str, bytes] | None:
    """The chosen photo in both sizes, or None."""
    cover = msg.get("private_cover")
    if cover is None:
        return None
    try:
        return {role: jpeg_bytes(cover.get(role)) for role in ("details", "thumbnail")}
    except ValueError as err:
        raise HomeAssistantError(translation_domain=DOMAIN, translation_key="invalid_cover") from err


async def _upload(client: McClient, images: dict[str, bytes]) -> dict[str, Any]:
    return {field: await client.upload_cover(images[role], role)
            for role, field in (("details", "detailsImage"), ("thumbnail", "thumbnail"))}


def _attach(payload: dict[str, Any], images: dict[str, Any], generated: bool = False) -> None:
    for field, image in images.items():
        if image:
            payload[field] = {"landscapeMediaId": image, "portraitMediaId": None,
                              "portraitIsAiGenerated": generated, "landscapeIsAiGenerated": generated}


def _validated(msg: dict[str, Any]) -> dict[str, Any]:
    try:
        validated: dict[str, Any] = RECIPE(msg.get("recipe") or {})
        return validated
    except vol.Invalid as err:
        raise HomeAssistantError(translation_domain=DOMAIN, translation_key="recipe_data_invalid") from err


async def _create(hass: HomeAssistant, client: McClient, msg: dict[str, Any]) -> dict[str, Any]:
    """A new recipe: store it as a draft first, then add the picture and make it private."""
    data = _validated(msg)
    english = client.language.startswith("en")
    blank = Recipe(title=data["title"], language=client.language,
                   complexity_id=(COMPLEXITY_EN["medium"] if english else COMPLEXITY_DE["mittel"]))
    try:
        recipe = apply(blank, data)
    except vol.Invalid as err:
        raise HomeAssistantError(translation_domain=DOMAIN, translation_key="recipe_data_invalid") from err
    if msg.get("split_amounts"):
        recipe.steps = split_amounts(recipe.steps)
    private = bool(msg.get("private"))
    if private:
        _check_private(recipe)
    images = _images(msg)
    try:
        recipe_id = (await client.create_recipe(build_payload(recipe, status=STATUS_DRAFT)))["id"]
    except (McApiError, ValueError, KeyError, TypeError, aiohttp.ClientError, TimeoutError) as err:
        raise HomeAssistantError(translation_domain=DOMAIN, translation_key="recipe_save_failed") from err
    status: Any = STATUS_DRAFT
    # The recipe exists from here on. Report a later failure instead of raising,
    # so that another tap does not create it a second time.
    complete = True
    if private or images:
        try:
            if images is None:
                images = await hass.async_add_executor_job(default_cover)
            stored = await client.get_own_recipe(recipe_id)
            payload = build_payload(recipe, status=STATUS_PRIVATE if private else STATUS_DRAFT, existing=stored)
            _attach(payload, await _upload(client, images))
            await client.update_recipe(recipe_id, payload)
            status = (await client.get_own_recipe(recipe_id)).get("status")
            complete = not private or status == STATUS_PRIVATE
        except (McApiError, ValueError, KeyError, TypeError, aiohttp.ClientError, TimeoutError):
            complete = False
    return {"recipe_id": recipe_id, "status": status, "complete": complete}


def rewrite_would_lose(stored: dict[str, Any]) -> bool:
    """Saving rewrites the whole recipe; refuse when that would drop parts of it.

    Recipes from the manufacturer's editor can hold more than we rebuild: several portion
    sizes, several or programme settings in one step, or ingredients attached to a step.
    """
    sizes = stored.get("servingSizes") or []
    if len(sizes) > 1:
        return True
    return any(step.get("ingredients") or (step.get("mode") or {}).get("modeSetting")
               or len((step.get("mode") or {}).get("deviceSettings") or []) > 1
               for size in sizes for step in size.get("steps") or [])


def media_id(image: dict[str, Any] | None) -> Any:
    image = image or {}
    return (image.get("landscapeMedia") or {}).get("id") or image.get("landscapeMediaId")


def editable_view(stored: dict[str, Any]) -> dict[str, Any]:
    recipe = recipe_from_api(stored)
    view: dict[str, Any] = {key: value for key, value in asdict(recipe).items() if key in (
        "title", "description", "servings", "serving_unit", "preparation_min", "ready_in_min", "groups", "steps",
        "complexity_id", "category_ids")}
    view["status"] = stored.get("status")
    view["editable"] = not rewrite_would_lose(stored)
    view["options"] = options(recipe.language)
    return view


async def edit_command(hass: HomeAssistant, client: McClient, msg: dict[str, Any]) -> dict[str, Any]:
    """recipe_new and recipe_get fill the editor; recipe_create, recipe_save and recipe_delete write."""
    if msg["action"] == "recipe_new":
        return {"options": options(client.language),
                "serving_unit": "servings" if client.language.startswith("en") else "Portionen"}
    if msg["action"] == "recipe_create":
        return await _create(hass, client, msg)
    if msg.get("recipe_id") is None:
        raise HomeAssistantError(translation_domain=DOMAIN, translation_key="recipe_data_invalid")
    recipe_id = int(msg["recipe_id"])
    if msg["action"] == "recipe_delete":
        try:
            # Reading it first proves that it is one of this account's own recipes.
            await client.get_own_recipe(recipe_id)
            await client.trash_recipe(recipe_id)
        except (McApiError, KeyError, TypeError, aiohttp.ClientError, TimeoutError) as err:
            raise HomeAssistantError(translation_domain=DOMAIN, translation_key="recipe_delete_failed") from err
        return {"deleted": recipe_id}
    try:
        stored = await client.get_own_recipe(recipe_id)
        if msg["action"] == "recipe_get":
            return editable_view(stored)
        if rewrite_would_lose(stored):
            raise HomeAssistantError(translation_domain=DOMAIN, translation_key="edit_would_lose_data")
        data = _validated(msg)
        # Nutrients and language stay as stored.
        try:
            recipe = apply(recipe_from_api(stored), data)
        except vol.Invalid as err:
            raise HomeAssistantError(translation_domain=DOMAIN, translation_key="recipe_data_invalid") from err
        if msg.get("split_amounts"):
            # The Smart shows no text during a programme step: amounts get a step of their own.
            recipe.steps = split_amounts(recipe.steps)
        status = STATUS_PRIVATE if msg.get("private") else stored.get("status") or STATUS_DRAFT
        if status == STATUS_PRIVATE:
            _check_private(recipe)
        chosen = _images(msg)
        payload = build_payload(recipe, status=status, existing=stored)
        images = {field: media_id(stored.get(field)) for field in ("detailsImage", "thumbnail")}
        replaced = bool(chosen or msg.get("new_cover") or (msg.get("private") and not all(images.values())))
        if replaced:
            upload_images = chosen if chosen is not None else await hass.async_add_executor_job(default_cover)
            images = await _upload(client, upload_images)
        old = stored.get("detailsImage") or {}
        _attach(payload, images, False if replaced else bool(old.get("landscapeIsAiGenerated")))
        await client.update_recipe(recipe_id, payload)
        return editable_view(await client.get_own_recipe(recipe_id))
    except (McApiError, ValueError, KeyError, TypeError, aiohttp.ClientError, TimeoutError) as err:
        raise HomeAssistantError(translation_domain=DOMAIN, translation_key="recipe_save_failed") from err
