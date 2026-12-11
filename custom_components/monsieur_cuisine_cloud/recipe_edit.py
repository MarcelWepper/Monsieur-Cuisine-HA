"""Read and save an own recipe for the panel's editor."""
from dataclasses import asdict

import aiohttp
import voluptuous as vol
from homeassistant.exceptions import HomeAssistantError

from .const import DOMAIN
from .mcbridge.client import McApiError
from .mcbridge.cover import default_cover
from .mcbridge.models import (MAX_SPEED, MAX_TITLE, Ingredient, IngredientGroup, MachineSetting, Step)
from .mcbridge.payload import STATUS_DRAFT, STATUS_PRIVATE, build_payload, recipe_from_api


def _text(limit, minimum=0):
    return vol.All(str, vol.Length(min=minimum, max=limit))


def _number(maximum, minimum=0):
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
})


def rewrite_would_lose(stored) -> bool:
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


def media_id(image):
    image = image or {}
    return (image.get("landscapeMedia") or {}).get("id") or image.get("landscapeMediaId")


def editable_view(stored) -> dict:
    recipe = recipe_from_api(stored)
    view = {key: value for key, value in asdict(recipe).items() if key in (
        "title", "description", "servings", "serving_unit", "preparation_min", "ready_in_min", "groups", "steps")}
    view["status"] = stored.get("status")
    view["editable"] = not rewrite_would_lose(stored)
    return view


async def edit_command(hass, client, msg):
    """recipe_get returns the editable fields; recipe_save writes them back."""
    if msg.get("recipe_id") is None:
        raise HomeAssistantError(translation_domain=DOMAIN, translation_key="recipe_data_invalid")
    recipe_id = int(msg["recipe_id"])
    try:
        stored = await client.get_own_recipe(recipe_id)
        if msg["action"] == "recipe_get":
            return editable_view(stored)
        if rewrite_would_lose(stored):
            raise HomeAssistantError(translation_domain=DOMAIN, translation_key="edit_would_lose_data")
        try:
            data = RECIPE(msg.get("recipe") or {})
        except vol.Invalid as err:
            raise HomeAssistantError(translation_domain=DOMAIN, translation_key="recipe_data_invalid") from err
        # Categories, difficulty, nutrients and language stay as stored.
        recipe = recipe_from_api(stored)
        for key in ("title", "description", "servings", "serving_unit", "preparation_min", "ready_in_min"):
            setattr(recipe, key, data[key])
        recipe.groups = [IngredientGroup(name=group["name"], ingredients=[Ingredient(**i) for i in group["ingredients"]])
                         for group in data["groups"]]
        recipe.steps = [Step(title=step["title"], description=step["description"],
                             setting=MachineSetting(**step["setting"]) if step["setting"] else None)
                        for step in data["steps"]]
        status = stored.get("status") or STATUS_DRAFT
        if status == STATUS_PRIVATE and (recipe.preparation_min < 1 or recipe.ready_in_min < 1):
            raise HomeAssistantError(translation_domain=DOMAIN, translation_key="recipe_times_required")
        payload = build_payload(recipe, status=status, existing=stored)
        images = {field: media_id(stored.get(field)) for field in ("detailsImage", "thumbnail")}
        if msg.get("new_cover"):
            drawn = await hass.async_add_executor_job(default_cover, recipe.title)
            images = {field: await client.upload_cover(drawn[role], role)
                      for role, field in (("details", "detailsImage"), ("thumbnail", "thumbnail"))}
        for field, image in images.items():
            if image:
                old = stored.get(field) or {}
                generated = False if msg.get("new_cover") else bool(old.get("landscapeIsAiGenerated"))
                payload[field] = {"landscapeMediaId": image, "portraitMediaId": None,
                                  "portraitIsAiGenerated": generated, "landscapeIsAiGenerated": generated}
        await client.update_recipe(recipe_id, payload)
        return editable_view(await client.get_own_recipe(recipe_id))
    except (McApiError, ValueError, KeyError, TypeError, aiohttp.ClientError, TimeoutError) as err:
        raise HomeAssistantError(translation_domain=DOMAIN, translation_key="recipe_save_failed") from err
