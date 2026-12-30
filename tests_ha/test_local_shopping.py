"""The shopping list actions in the local kitchen, without a Lidl account (H020)."""
from __future__ import annotations

from typing import Any

import pytest
from homeassistant.config_entries import SOURCE_USER
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError
from homeassistant.setup import async_setup_component

from custom_components.monsieur_cuisine_cloud.const import CONF_REGION, DOMAIN


async def _kitchen(hass: HomeAssistant) -> Any:
    assert await async_setup_component(hass, "http", {})
    flow = await hass.config_entries.flow.async_init(DOMAIN, context={"source": SOURCE_USER})
    done = await hass.config_entries.flow.async_configure(flow["flow_id"], {CONF_REGION: "LOCAL"})
    await hass.async_block_till_done()
    return done["result"].runtime_data["store"]


async def _call(hass: HomeAssistant, action: str, **data: Any) -> Any:
    return await hass.services.async_call(DOMAIN, action, data, blocking=True, return_response=True)


async def _recipe(hass: HomeAssistant, ingredients: list[dict[str, str]]) -> int:
    saved = await _call(hass, "save_recipe", recipe={
        "title": "Soup", "servings": 2, "preparation_min": 1, "ready_in_min": 1,
        "groups": [{"ingredients": ingredients}], "steps": [{"description": "Mix."}]})
    return int(saved["recipe_id"])


async def test_a_local_recipe_goes_on_the_list_once(hass: HomeAssistant) -> None:
    store = await _kitchen(hass)
    recipe_id = await _recipe(hass, [{"name": "Flour", "amount": "200", "unit": "g"}, {"name": "Salt"}])
    await _call(hass, "add_to_shopping_list", recipe_ids=[recipe_id])
    items = await store.list_shopping()
    assert {(i["name"], i["amount"], i["unit"], i["source"]) for i in items} == {
        ("Flour", "200", "g", "recipe"), ("Salt", "", "", "recipe")}

    await store.set_shopping_checked(items[0]["id"], True)
    await _call(hass, "add_to_shopping_list", recipe_ids=[recipe_id])
    again = await store.list_shopping()
    assert len(again) == 2
    assert not any(item["checked"] for item in again)


async def test_staples_stay_off_the_kitchens_own_list_when_chosen(hass: HomeAssistant) -> None:
    store = await _kitchen(hass)
    recipe_id = await _recipe(hass, [{"name": "Salt"}, {"name": "Flour", "amount": "200", "unit": "g"}])
    entry = hass.config_entries.async_entries(DOMAIN)[0]
    form = await hass.config_entries.options.async_init(entry.entry_id)
    form = await hass.config_entries.options.async_configure(form["flow_id"], {"next_step_id": "shopping"})
    await hass.config_entries.options.async_configure(form["flow_id"], {"list_style": "auto", "skip_staples": True})
    await _call(hass, "add_to_shopping_list", recipe_ids=[recipe_id])
    assert [item["name"] for item in await store.list_shopping()] == ["Flour"]


async def test_a_recipe_without_ingredients_is_refused(hass: HomeAssistant) -> None:
    store = await _kitchen(hass)
    recipe = await hass.config_entries.async_entries(DOMAIN)[0].runtime_data["client"].create_recipe(
        {"title": "Empty", "servingSizes": [{"id": 1, "ingredientGroups": []}]})
    with pytest.raises(HomeAssistantError) as refused:
        await _call(hass, "add_to_shopping_list", recipe_ids=[recipe["id"]])
    assert refused.value.translation_key == "shopping_write_failed"
    assert await store.list_shopping() == []


async def test_clearing_empties_the_local_list_and_keeps_the_deletions(hass: HomeAssistant) -> None:
    store = await _kitchen(hass)
    await store.upsert_shopping_item(name="Milk")
    await store.upsert_shopping_item(name="Eggs", amount="6")
    # Clearing applies to the list as last shown, so show the new items first.
    await hass.config_entries.async_entries(DOMAIN)[0].runtime_data["account"].async_refresh()
    await _call(hass, "clear_shopping_list")
    assert await store.list_shopping() == []
    deleted = await store.list_shopping(include_deleted=True)
    assert {item["name"] for item in deleted if item["deleted"]} == {"Milk", "Eggs"}
