"""Fixtures for the Home Assistant test harness."""
from __future__ import annotations

import shutil
from collections.abc import Generator
from pathlib import Path
from unittest.mock import AsyncMock, patch

import pytest
from homeassistant.core import HomeAssistant
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.monsieur_cuisine_cloud.const import DOMAIN
from custom_components.monsieur_cuisine_cloud.skills import SKILLS_DIR

pytest_plugins = "pytest_homeassistant_custom_component"

DEVICES = [{"id": "smart-1", "modelName": "MC3.0", "iotConnectionStatus": "CONNECT"}]


@pytest.fixture
def clean_skills(hass: HomeAssistant) -> Generator[None]:
    """The harness keeps its config folder between runs, so skill files must not survive a test."""
    folder = Path(hass.config.path(SKILLS_DIR))
    shutil.rmtree(folder, ignore_errors=True)
    yield
    shutil.rmtree(folder, ignore_errors=True)


@pytest.fixture(autouse=True)
def auto_enable_custom_integrations(enable_custom_integrations):
    """Load the integration from custom_components/."""
    yield


@pytest.fixture
def config_entry() -> MockConfigEntry:
    return MockConfigEntry(
        domain=DOMAIN,
        title="Test account",
        unique_id="user-1",
        version=2,
        data={"region": "DE", "jwt": "secret-jwt-value", "companion_app_id": "companion-1", "user_id": "user-1"},
    )


@pytest.fixture
def mock_cloud() -> Generator[dict[str, AsyncMock]]:
    """Replace every cloud call; the live stream is not started."""
    base = "custom_components.monsieur_cuisine_cloud"
    with (
        patch(f"{base}.mcbridge.client.McClient.get_devices", AsyncMock(return_value=DEVICES)) as devices,
        patch(f"{base}.mcbridge.client.McClient.list_own_recipes",
              AsyncMock(return_value={"total": 3, "items": []})) as recipes,
        patch(f"{base}.mcbridge.client.McClient.get_shopping_list",
              AsyncMock(return_value={"recipes": [], "items": []})) as shopping,
        patch(f"{base}.mcbridge.client.McClient.get_weekly_planner",
              AsyncMock(return_value={"weeklyPlanner": []})) as planner,
        patch(f"{base}.McLiveCoordinator.async_start") as live_start,
        patch(f"{base}.McLiveCoordinator.async_stop", AsyncMock()) as live_stop,
    ):
        yield {"devices": devices, "recipes": recipes, "shopping": shopping,
               "planner": planner, "live_start": live_start, "live_stop": live_stop}
