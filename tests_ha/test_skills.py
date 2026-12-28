"""Loadable Markdown cooking skills for the AI assistant and Cooking bot tab."""
from __future__ import annotations

from pathlib import Path

import pytest
from homeassistant.auth.permissions import PolicyPermissions
from homeassistant.core import Context, HomeAssistant
from homeassistant.exceptions import Unauthorized
from homeassistant.helpers import llm
from homeassistant.setup import async_setup_component

from custom_components.monsieur_cuisine_cloud.const import DOMAIN
from custom_components.monsieur_cuisine_cloud.recipe_panel import run_command
from custom_components.monsieur_cuisine_cloud.skills import (
    SKILLS_DIR,
    delete_skill,
    list_skills,
    read_skill,
    save_skill,
)


pytestmark = pytest.mark.usefixtures("clean_skills")


def _context() -> llm.LLMContext:
    return llm.LLMContext(platform="test", context=Context(), language="de",
                          assistant="conversation", device_id=None)


async def _setup(hass, config_entry):
    assert await async_setup_component(hass, "http", {})
    config_entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(config_entry.entry_id)
    await hass.async_block_till_done()


async def test_skills_storage_and_llm_tool(hass: HomeAssistant, config_entry, mock_cloud) -> None:
    await _setup(hass, config_entry)
    api_id = f"{DOMAIN}-{config_entry.entry_id}"

    # No skills yet -> load_skill tool is not exposed and prompt stays clean.
    instance = await llm.async_get_api(hass, api_id, _context())
    assert "load_skill" not in {tool.name for tool in instance.tools}
    assert "Available cooking skills" not in instance.api_prompt

    # Save a flat skill and a folder-based SKILL.md skill.
    await save_skill(
        hass,
        "wochenplan",
        "---\nname: Wochenplan\ndescription: Plant 5 Gerichte ohne Pilze.\n---\n\n# Schritte\n1. Vorschlag machen.\n",
    )
    folder_skill = Path(hass.config.path(SKILLS_DIR)) / "meal-prep" / "SKILL.md"
    folder_skill.parent.mkdir(parents=True, exist_ok=True)
    folder_skill.write_text("# Meal Prep\nKoche 3 Tage vor.\n", encoding="utf-8")

    listed = await list_skills(hass)
    assert [item["slug"] for item in listed] == ["meal-prep", "wochenplan"]
    assert listed[0]["name"] == "Meal Prep"
    assert listed[0]["description"] == "Koche 3 Tage vor."
    assert listed[1]["name"] == "Wochenplan"
    assert listed[1]["description"] == "Plant 5 Gerichte ohne Pilze."

    # Available even at read-only access level.
    hass.config_entries.async_update_entry(config_entry, options={**config_entry.options, "ai_access": "read"})
    instance = await llm.async_get_api(hass, api_id, _context())
    tools = {tool.name: tool for tool in instance.tools}
    assert "load_skill" in tools
    assert "- wochenplan: Plant 5 Gerichte ohne Pilze." in instance.api_prompt
    assert "- meal-prep: Koche 3 Tage vor." in instance.api_prompt

    loaded = await tools["load_skill"].async_call(hass, llm.ToolInput("load_skill", {"name": "wochenplan"}), _context())
    assert loaded == {"name": "wochenplan", "title": "Wochenplan", "instructions": "# Schritte\n1. Vorschlag machen."}

    missing = await tools["load_skill"].async_call(hass, llm.ToolInput("load_skill", {"name": "nope"}), _context())
    assert missing.error and "Unknown skill" in missing.data["error"]

    # Path traversal / invalid slugs are refused.
    with pytest.raises(ValueError):
        await save_skill(hass, "../escape", "bad")
    with pytest.raises(ValueError):
        await read_skill(hass, "../../etc/passwd")

    assert await delete_skill(hass, "meal-prep") is True
    assert not folder_skill.exists()
    assert await delete_skill(hass, "wochenplan") is True
    assert await list_skills(hass) == []


async def test_panel_skill_commands_and_permissions(hass: HomeAssistant, config_entry, mock_cloud, hass_admin_user, hass_read_only_user) -> None:
    await _setup(hass, config_entry)

    class _Conn:
        def __init__(self, user):
            self.user = user
            self.results = []

        def send_result(self, msg_id, payload):
            self.results.append((msg_id, payload))

        def context(self, msg):
            return Context(user_id=self.user.id)

    admin_conn = _Conn(hass_admin_user)
    await run_command(hass, admin_conn, {
        "id": 1, "action": "skill_save", "account": config_entry.entry_id,
        "skill": "resteverwertung", "content": "---\nname: Reste\ndescription: Nutzt Vorräte.\n---\nSuche erst eigene Rezepte.",
    })
    assert admin_conn.results[-1][1]["slug"] == "resteverwertung"

    await run_command(hass, admin_conn, {"id": 2, "action": "skills_list", "account": config_entry.entry_id})
    assert [s["slug"] for s in admin_conn.results[-1][1]["skills"]] == ["resteverwertung"]

    await run_command(hass, admin_conn, {"id": 3, "action": "skill_get", "account": config_entry.entry_id, "skill": "resteverwertung"})
    assert "Suche erst eigene Rezepte." in admin_conn.results[-1][1]["content"]

    # Non-admin user cannot save or delete skills.
    ro_conn = _Conn(hass_read_only_user)
    with pytest.raises(Unauthorized):
        await run_command(hass, ro_conn, {
            "id": 4, "action": "skill_save", "account": config_entry.entry_id,
            "skill": "hack", "content": "no",
        })
    with pytest.raises(Unauthorized):
        await run_command(hass, ro_conn, {
            "id": 5, "action": "skill_delete", "account": config_entry.entry_id,
            "skill": "resteverwertung",
        })

    await run_command(hass, admin_conn, {"id": 6, "action": "skill_delete", "account": config_entry.entry_id, "skill": "resteverwertung"})
    assert admin_conn.results[-1][1] == {"deleted": True}


async def test_a_user_without_access_gets_no_household_details(
    hass: HomeAssistant, config_entry, mock_cloud, hass_read_only_user,
) -> None:
    """Skills, preferences and the list name reach an agent only for people who may read the account (H026)."""
    await _setup(hass, config_entry)
    await save_skill(hass, "secret-skill", "# Secret\nThe household plan.\n")
    hass.states.async_set("todo.family", "0", {"friendly_name": "Family list"})
    hass.config_entries.async_update_entry(config_entry, options={
        "ai_instructions": "No nuts for Kim", "shopping_list": "todo.family"})
    context = llm.LLMContext(platform="test", context=Context(user_id=hass_read_only_user.id), language="en",
                             assistant="conversation", device_id=None)
    private = ("secret-skill", "No nuts for Kim", "Family list")
    api_id = f"{DOMAIN}-{config_entry.entry_id}"

    allowed = await llm.async_get_api(hass, api_id, context)
    assert all(text in allowed.api_prompt for text in private)
    load = next(tool for tool in allowed.tools if tool.name == "load_skill")
    call = llm.ToolInput("load_skill", {"name": "secret-skill"})
    assert (await load.async_call(hass, call, context))["title"] == "Secret Skill"

    hass_read_only_user.groups = []
    hass_read_only_user.permissions = PolicyPermissions({}, None)
    refused = await llm.async_get_api(hass, api_id, context)
    assert not any(text in refused.api_prompt for text in private)
    assert "load_skill" not in {tool.name for tool in refused.tools}
    assert (await load.async_call(hass, call, context)).error
