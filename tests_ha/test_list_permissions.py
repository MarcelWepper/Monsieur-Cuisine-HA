"""The recipe list actions check the caller's permission on the account (H025)."""
from __future__ import annotations

from unittest.mock import AsyncMock, patch

import pytest
from homeassistant.auth.permissions import PolicyPermissions
from homeassistant.core import Context, HomeAssistant
from homeassistant.exceptions import HomeAssistantError, Unauthorized
from homeassistant.helpers import llm
from homeassistant.setup import async_setup_component

from custom_components.monsieur_cuisine_cloud.const import DOMAIN
from custom_components.monsieur_cuisine_cloud.llm_api import AddToFavourites, GetFavourites

BASE = "custom_components.monsieur_cuisine_cloud.mcbridge.client.McClient"
READ = {
    "list_recipe_lists": ("list_custom_lists", {}),
    "list_recipes_in_list": ("list_recipes_in_list", {"list_id": 0}),
}
WRITE = {
    "create_recipe_list": ("create_custom_list", {"name": "Soups"}),
    "rename_recipe_list": ("rename_custom_list", {"list_id": 4, "name": "Soups"}),
    "delete_recipe_list": ("delete_custom_list", {"list_id": 4}),
    "add_recipes_to_list": ("add_recipes_to_list", {"translation_ids": [7]}),
    "remove_recipes_from_list": ("remove_recipes_from_list", {"translation_ids": [7]}),
}
ALL = READ | WRITE


async def _setup(hass: HomeAssistant, config_entry) -> None:
    assert await async_setup_component(hass, "http", {})
    config_entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(config_entry.entry_id)
    await hass.async_block_till_done()


async def _call(hass: HomeAssistant, action: str, context: Context) -> AsyncMock:
    method, data = ALL[action]
    with patch(f"{BASE}.{method}", AsyncMock(return_value={})) as cloud:
        try:
            await hass.services.async_call(DOMAIN, action, data, blocking=True, return_response=True, context=context)
        except Unauthorized:
            cloud.assert_not_awaited()
            raise
    return cloud


@pytest.mark.parametrize("action", ALL)
async def test_a_user_without_access_is_refused(hass: HomeAssistant, config_entry, mock_cloud, hass_read_only_user, action) -> None:
    await _setup(hass, config_entry)
    hass_read_only_user.groups = []
    hass_read_only_user.permissions = PolicyPermissions({}, None)
    with pytest.raises(Unauthorized):
        await _call(hass, action, Context(user_id=hass_read_only_user.id))


@pytest.mark.parametrize("action", WRITE)
async def test_a_read_only_user_cannot_change_lists(hass: HomeAssistant, config_entry, mock_cloud, hass_read_only_user, action) -> None:
    await _setup(hass, config_entry)
    with pytest.raises(Unauthorized):
        await _call(hass, action, Context(user_id=hass_read_only_user.id))


@pytest.mark.parametrize("action", READ)
async def test_a_read_only_user_can_read_lists(hass: HomeAssistant, config_entry, mock_cloud, hass_read_only_user, action) -> None:
    await _setup(hass, config_entry)
    (await _call(hass, action, Context(user_id=hass_read_only_user.id))).assert_awaited_once()


@pytest.mark.parametrize("action", ALL)
async def test_an_admin_and_an_automation_may_do_everything(hass: HomeAssistant, config_entry, mock_cloud, hass_admin_user, action) -> None:
    await _setup(hass, config_entry)
    (await _call(hass, action, Context(user_id=hass_admin_user.id))).assert_awaited_once()
    (await _call(hass, action, Context())).assert_awaited_once()


@pytest.mark.parametrize("action", ALL)
async def test_an_inactive_or_unknown_user_is_refused(hass: HomeAssistant, config_entry, mock_cloud, hass_admin_user, action) -> None:
    await _setup(hass, config_entry)
    with pytest.raises(Unauthorized):
        await _call(hass, action, Context(user_id="gone"))
    hass_admin_user.is_active = False
    with pytest.raises(Unauthorized):
        await _call(hass, action, Context(user_id=hass_admin_user.id))


async def test_the_favourites_tools_follow_the_same_permission(hass: HomeAssistant, config_entry, mock_cloud, hass_read_only_user) -> None:
    await _setup(hass, config_entry)
    context = llm.LLMContext(platform="test", context=Context(user_id=hass_read_only_user.id), language="en",
                             assistant="conversation", device_id=None)
    with (
        patch(f"{BASE}.list_custom_lists", AsyncMock(return_value=[])),
        patch(f"{BASE}.list_recipes_in_list", AsyncMock(return_value={})),
        patch(f"{BASE}.get_own_recipe", AsyncMock(return_value={"translationId": 7})),
        patch(f"{BASE}.add_recipes_to_list", AsyncMock()) as add,
    ):
        await GetFavourites(config_entry.entry_id).run(hass, context, {})
        with pytest.raises(HomeAssistantError):
            await AddToFavourites(config_entry.entry_id).run(hass, context, {"recipe_id": 5})
        add.assert_not_awaited()
        hass_read_only_user.groups = []
        hass_read_only_user.permissions = PolicyPermissions({}, None)
        with pytest.raises(HomeAssistantError):
            await GetFavourites(config_entry.entry_id).run(hass, context, {})
