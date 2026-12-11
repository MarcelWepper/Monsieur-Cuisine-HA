"""Home Assistant action tests for modifying the weekly planner."""
from __future__ import annotations

from datetime import date, timedelta
from unittest.mock import AsyncMock, patch

import pytest
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError
from homeassistant.setup import async_setup_component

from custom_components.monsieur_cuisine_cloud.const import DATA_ACCOUNT, DOMAIN

BASE = "custom_components.monsieur_cuisine_cloud.mcbridge.client.McClient"


async def _setup(hass: HomeAssistant, config_entry) -> None:
    assert await async_setup_component(hass, "http", {})
    config_entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(config_entry.entry_id)
    await hass.async_block_till_done()


async def test_weekly_planner_actions_and_refresh(hass: HomeAssistant, config_entry, mock_cloud) -> None:
    await _setup(hass, config_entry)
    account_coord = config_entry.runtime_data[DATA_ACCOUNT]
    today = date.today()
    day_one = today + timedelta(days=2)
    day_two = today + timedelta(days=3)

    account_coord.async_set_updated_data({
        **(account_coord.data or {}),
        "planner": [{"id": 55, "plannedTime": f"{day_one.isoformat()} 00:00:00",
                     "recipe": {"id": 12, "name": "Suppe", "duration": 25}}],
    })
    listed = await hass.services.async_call(
        DOMAIN, "get_weekly_planner", {"config_entry_id": config_entry.entry_id},
        blocking=True, return_response=True,
    )
    assert listed["entries"][0]["entry_id"] == 55

    plan_mock = AsyncMock()
    change_mock = AsyncMock()
    refresh_mock = AsyncMock()

    with (
        patch(f"{BASE}.plan_recipe", plan_mock),
        patch(f"{BASE}.change_planned", change_mock),
        patch.object(account_coord, "async_refresh", refresh_mock),
    ):
        added = await hass.services.async_call(
            DOMAIN, "add_to_weekly_planner",
            {"config_entry_id": config_entry.entry_id, "recipe_id": 12, "date": day_one.isoformat()},
            blocking=True, return_response=True,
        )
        assert added == {"done": True}
        plan_mock.assert_awaited_once_with(12, day_one)

        moved = await hass.services.async_call(
            DOMAIN, "move_in_weekly_planner",
            {"config_entry_id": config_entry.entry_id, "entry_id": 55, "date": day_two.isoformat()},
            blocking=True, return_response=True,
        )
        assert moved == {"done": True}
        change_mock.assert_any_await([{"id": 55, "plannedTime": f"{day_two.isoformat()} 00:00:00", "status": True}])

        removed = await hass.services.async_call(
            DOMAIN, "remove_from_weekly_planner",
            {"config_entry_id": config_entry.entry_id, "entry_id": 55},
            blocking=True, return_response=True,
        )
        assert removed == {"done": True}
        change_mock.assert_any_await([{"id": 55, "status": False}])
        assert refresh_mock.await_count == 3

        too_far = today + timedelta(days=405)
        with pytest.raises(HomeAssistantError) as err_far:
            await hass.services.async_call(
                DOMAIN, "add_to_weekly_planner",
                {"config_entry_id": config_entry.entry_id, "recipe_id": 12, "date": too_far.isoformat()},
                blocking=True, return_response=True,
            )
        assert err_far.value.translation_key == "planner_write_failed"

        too_old = today - timedelta(days=10)
        with pytest.raises(HomeAssistantError) as err_old:
            await hass.services.async_call(
                DOMAIN, "move_in_weekly_planner",
                {"config_entry_id": config_entry.entry_id, "entry_id": 55, "date": too_old.isoformat()},
                blocking=True, return_response=True,
            )
        assert err_old.value.translation_key == "planner_write_failed"
