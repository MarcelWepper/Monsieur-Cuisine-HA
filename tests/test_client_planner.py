"""Unit tests for McClient weekly planner write methods."""
import asyncio
from datetime import date
import sys
from pathlib import Path
from unittest.mock import AsyncMock

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "custom_components" / "monsieur_cuisine_cloud"))

from mcbridge.client import McClient  # noqa: E402


class _DummyAuth:
    async def token(self) -> str:
        return "tok"


def test_plan_recipe_and_change_planned_request_bodies():
    client = McClient(None, _DummyAuth(), language="de-DE")  # type: ignore[arg-type]
    calls = []

    async def fake_request(method, path, *, params=None, json=None, **kwargs):
        calls.append((method, path, json))
        return {}

    client._request = AsyncMock(side_effect=fake_request)

    asyncio.run(client.plan_recipe(42, date(2026, 12, 15)))
    asyncio.run(client.change_planned([{"id": 99, "plannedTime": "2026-12-16 00:00:00", "status": True}]))
    asyncio.run(client.change_planned([{"id": 99, "status": False}]))

    assert calls == [
        ("POST", "api/v1/users/weeklyPlanner", {"recipeId": 42, "plannedTime": "2026-12-15 00:00:00"}),
        ("PATCH", "api/v1/users/weeklyPlanner", [{"id": 99, "plannedTime": "2026-12-16 00:00:00", "status": True}]),
        ("PATCH", "api/v1/users/weeklyPlanner", [{"id": 99, "status": False}]),
    ]
