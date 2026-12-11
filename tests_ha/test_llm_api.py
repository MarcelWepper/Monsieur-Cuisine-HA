"""Recipe tools for AI assistants, and the shopping list option."""
from __future__ import annotations

from unittest.mock import AsyncMock, patch

from homeassistant.core import Context, HomeAssistant
from homeassistant.data_entry_flow import FlowResultType
from homeassistant.helpers import llm
from homeassistant.setup import async_setup_component

from custom_components.monsieur_cuisine_cloud.const import DOMAIN

BASE = "custom_components.monsieur_cuisine_cloud.mcbridge.client.McClient"


def _context() -> llm.LLMContext:
    return llm.LLMContext(platform="test", context=Context(), language="de",
                          assistant="conversation", device_id=None)


async def _setup(hass, config_entry):
    assert await async_setup_component(hass, "http", {})
    config_entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(config_entry.entry_id)
    await hass.async_block_till_done()


async def test_agents_can_pick_the_recipe_tools(hass: HomeAssistant, config_entry, mock_cloud) -> None:
    await _setup(hass, config_entry)
    api_id = f"{DOMAIN}-{config_entry.entry_id}"
    apis = {api.id: api for api in llm.async_get_apis(hass)}
    assert api_id in apis
    # Home Assistant 2026.12+ adds dataclass slots such as requires_admin on llm.API.
    for field in getattr(llm.API, "__dataclass_fields__", ()):
        assert hasattr(apis[api_id], field)

    instance = await llm.async_get_api(hass, api_id, _context())
    names = {tool.name for tool in instance.tools}
    assert {"search_recipes", "get_recipe", "save_recipe", "add_to_shopping_list",
            "get_cooking_status", "open_recipe_on_smart"} <= names
    assert "repair_recipe" not in names  # it replaces the recipe's picture
    assert "Monsieur Cuisine" in instance.api_prompt

    own = {"total": 1, "recipes": [{"id": 7, "title": "Käse-Lauch-Suppe", "status": "private-publish",
                                    "thumbnail": {"url": "https://example.invalid/p.jpg"}}]}
    tools = {tool.name: tool for tool in instance.tools}
    # Called directly: the conversation component (and its parser) is not part of this test setup.
    with patch(f"{BASE}.list_own_recipes", AsyncMock(return_value=own)):
        result = await tools["search_recipes"].async_call(
            hass, llm.ToolInput("search_recipes", {"query": "lauch"}), _context())
    assert [item["id"] for item in result["items"]] == [7]
    assert "image" not in result["items"][0]
    assert tools["search_recipes"].parameters({"query": "lauch"}) == {"query": "lauch"}

    bad = await tools["save_recipe"].async_call(
        hass, llm.ToolInput("save_recipe", {"recipe_json": "{not json"}), _context())
    assert bad.error and "JSON" in bad.data["error"]


async def test_the_option_withdraws_the_tools(hass: HomeAssistant, config_entry, mock_cloud) -> None:
    await _setup(hass, config_entry)
    api_id = f"{DOMAIN}-{config_entry.entry_id}"
    hass.config_entries.async_update_entry(config_entry, options={"ai_tools": False})
    await hass.async_block_till_done()
    assert api_id not in [api.id for api in llm.async_get_apis(hass)]
    hass.config_entries.async_update_entry(config_entry, options={"ai_tools": True})
    await hass.async_block_till_done()
    assert api_id in [api.id for api in llm.async_get_apis(hass)]
    assert await hass.config_entries.async_unload(config_entry.entry_id)
    assert api_id not in [api.id for api in llm.async_get_apis(hass)]


async def test_options_choose_the_shopping_list(hass: HomeAssistant, config_entry, mock_cloud) -> None:
    await _setup(hass, config_entry)
    hass.states.async_set("todo.bring_kuche", "3", {"friendly_name": "Küche", "supported_features": 127})
    flow = await hass.config_entries.options.async_init(config_entry.entry_id)
    assert flow["type"] is FlowResultType.MENU and "shopping" in flow["menu_options"]
    form = await hass.config_entries.options.async_configure(flow["flow_id"], {"next_step_id": "shopping"})
    assert form["type"] is FlowResultType.FORM
    done = await hass.config_entries.options.async_configure(
        form["flow_id"], {"shopping_list": "todo.bring_kuche", "list_style": "auto", "skip_staples": True})
    assert done["type"] is FlowResultType.CREATE_ENTRY
    assert config_entry.options["shopping_list"] == "todo.bring_kuche"
    assert config_entry.options["skip_staples"] is True

    instance = await llm.async_get_api(hass, f"{DOMAIN}-{config_entry.entry_id}", _context())
    assert '"Küche"' in instance.api_prompt


async def test_access_level_and_house_rules(hass: HomeAssistant, config_entry, mock_cloud) -> None:
    await _setup(hass, config_entry)
    flow = await hass.config_entries.options.async_init(config_entry.entry_id)
    form = await hass.config_entries.options.async_configure(flow["flow_id"], {"next_step_id": "assistant"})
    await hass.config_entries.options.async_configure(form["flow_id"], {
        "ai_tools": True, "ai_access": "read", "ai_instructions": "Hack 7 Minuten anbraten."})
    await hass.async_block_till_done()

    instance = await llm.async_get_api(hass, f"{DOMAIN}-{config_entry.entry_id}", _context())
    names = {tool.name for tool in instance.tools}
    assert "search_recipes" in names and "get_cooking_status" in names
    assert not names & {"save_recipe", "delete_recipe", "add_to_shopping_list", "open_recipe_on_smart",
                        "add_to_planner", "move_planned", "remove_planned"}
    assert "Hack 7 Minuten anbraten." in instance.api_prompt
    assert "cannot create, change or delete" in instance.api_prompt

    hass.config_entries.async_update_entry(config_entry, options={**config_entry.options, "ai_access": "shopping"})
    instance = await llm.async_get_api(hass, f"{DOMAIN}-{config_entry.entry_id}", _context())
    names = {tool.name for tool in instance.tools}
    assert {"add_to_shopping_list", "add_to_planner", "move_planned", "remove_planned"} <= names
    assert "save_recipe" not in names
