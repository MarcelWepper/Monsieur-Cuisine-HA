"""What the recipe panel shows for a Local Kitchen's own recipes (H029)."""
from __future__ import annotations

from datetime import timedelta
from typing import Any

from homeassistant.config_entries import SOURCE_USER
from homeassistant.core import HomeAssistant
from homeassistant.setup import async_setup_component
from homeassistant.util import dt as dt_util
import pytest

from custom_components.monsieur_cuisine_cloud.const import CONF_REGION, DOMAIN
from custom_components.monsieur_cuisine_cloud.recipe_panel import register_commands


@pytest.fixture
async def ask(hass: HomeAssistant, hass_ws_client: Any) -> Any:
    assert await async_setup_component(hass, "http", {})
    flow = await hass.config_entries.flow.async_init(DOMAIN, context={"source": SOURCE_USER})
    entry = (await hass.config_entries.flow.async_configure(flow["flow_id"], {CONF_REGION: "LOCAL"}))["result"]
    await hass.async_block_till_done()
    register_commands(hass)
    client = await hass_ws_client(hass)

    async def command(action: str, **data: Any) -> Any:
        await client.send_json_auto_id({"type": f"{DOMAIN}/recipes", "action": action, "account": entry.entry_id, **data})
        answer = await client.receive_json()
        assert answer["success"], answer
        return answer["result"]

    return command


async def _create(ask: Any, **changes: Any) -> int:
    created = await ask("recipe_create", private=True, recipe={
        "title": "Soup", "servings": 2, "serving_unit": "servings", "preparation_min": 1, "ready_in_min": 1,
        "groups": [{"name": "", "ingredients": [{"name": "Flour", "amount": "200", "unit": "g"}]}],
        "steps": [{"title": "", "description": "Mix.", "setting": None}], **changes})
    return int(created["recipe_id"])


async def test_the_planner_names_an_own_recipe_and_forgets_a_deleted_one(hass: HomeAssistant, ask: Any) -> None:
    recipe_id = await _create(ask)
    day = str(dt_util.now().date() + timedelta(days=1))
    await ask("planner_add", recipe_id=recipe_id, day=day)
    assert [(row["title"], row["day"]) for row in await ask("planner")] == [("Soup", day)]
    calendar = next(state for state in hass.states.async_all("calendar"))
    assert calendar.attributes["message"] == "Soup"

    await ask("recipe_delete", recipe_id=recipe_id)
    assert await ask("planner") == []


async def test_the_editor_keeps_difficulty_and_categories(ask: Any) -> None:
    offered = (await ask("recipe_new"))["options"]
    level, category = offered["difficulties"][-1]["id"], offered["categories"][0]["id"]
    recipe_id = await _create(ask, complexity_id=level, category_ids=[category])
    shown = await ask("recipe_get", recipe_id=recipe_id)
    assert (shown["complexity_id"], shown["category_ids"]) == (level, [category])
