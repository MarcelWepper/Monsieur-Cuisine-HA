"""The simulated Lidl cloud of the end-to-end test refuses what the real service refuses (H019)."""
import asyncio
import sys
from datetime import date
from pathlib import Path

import pytest
import yaml

ROOT = Path(__file__).resolve().parents[1]
sys.path.append(str(ROOT / "custom_components" / "monsieur_cuisine_cloud"))
sys.path.append(str(ROOT / "tools"))

# Another test replaces aiohttp globally with a stub: import the real one, then put the stub back.
_STUBS = {name: sys.modules.pop(name) for name in list(sys.modules)
          if name.split(".")[0] == "aiohttp" and not hasattr(sys.modules.get("aiohttp"), "ClientTimeout")}
import aiohttp  # noqa: E402
from aiohttp.test_utils import TestServer  # noqa: E402

from lidl_cloud_fixture import CODE, LidlCloud  # noqa: E402

if _STUBS:
    for _name in [name for name in sys.modules if name.split(".")[0] == "aiohttp"]:
        del sys.modules[_name]
    sys.modules.update(_STUBS)

from mcbridge import auth, client as client_module  # noqa: E402
from mcbridge.client import JwtAuth, McApiError, McClient  # noqa: E402


def with_cloud(monkeypatch, scenario):
    """Sign in with the integration's own client, then run the scenario."""
    async def main():
        cloud = LidlCloud()
        async with TestServer(cloud.application()) as server, aiohttp.ClientSession() as session:
            cloud.base = str(server.make_url("")).rstrip("/")
            monkeypatch.setattr(client_module, "API_BASE", cloud.base)
            monkeypatch.setattr(auth, "API_BASE", cloud.base)
            monkeypatch.setattr(client_module, "MIN_INTERVAL_S", 0)
            login = await auth.login_with_code(session, CODE, "v" * 43)
            client = McClient(session, JwtAuth(session, login["jwt"], login["companion_app_id"]))
            await scenario(cloud, client)
    asyncio.run(main())


def test_the_client_stays_inside_the_contract(monkeypatch):
    async def scenario(cloud, client):
        assert (await client.list_own_recipes(size=30))["total"] == 1
        await client.add_shopping_recipe(500, "51")
        await client.plan_recipe(42, date(2026, 12, 24))
        await client.add_recipes_to_list([9042])
        assert await client.bookmark_memberships() == {9042: [0]}
        cloud.expire_session()
        assert len(await client.get_devices()) == 1
        assert cloud.violations == []
    with_cloud(monkeypatch, scenario)


@pytest.mark.parametrize(("method", "path", "body", "reason"), [
    ("PUT", "api/v1/bookmarks/customList", [], "no Route"),
    ("GET", "api/v1/bookmarks/customList", None, "Invalid request header"),
    ("POST", "api/v1/users/shoppingList/recipes", {"recipeId": 500, "servingSizeId": 51}, "servingSizeId is text"),
    ("POST", "api/v1/users/shoppingList/recipes", [{"recipeId": 500, "servingSizeId": "51"}], "object expected"),
    ("POST", "api/v1/users/weeklyPlanner", {"recipeId": 42, "plannedTime": "2026-12-24"}, "plannedTime"),
    ("PATCH", "api/v1/users/weeklyPlanner", [{"id": 42, "status": False}], "id of a planner entry"),
    ("GET", "api/v1/users/weeklyPlanner/detail/1000/9000000", None, "at most one month"),
    ("GET", "api/v1/users/devices?extra=1", None, "unknown query parameters"),
    ("PATCH", "api/v3/auth/user/recipes/42", {"status": "draft"}, "only the trash status"),
])
def test_requests_outside_the_contract_are_recorded(monkeypatch, method, path, body, reason):
    async def scenario(cloud, client):
        with pytest.raises(McApiError):
            await client._request(method, path, json=body)
        assert len(cloud.violations) == 1 and reason in cloud.violations[0]
    with_cloud(monkeypatch, scenario)


def test_documented_refusals_are_no_violation(monkeypatch):
    """Own recipes are not in the catalogue and not accepted on the shopping list."""
    async def scenario(cloud, client):
        with pytest.raises(McApiError) as private:
            await client.get_recipe(42)
        assert (private.value.status, private.value.code) == (409, 40002)
        with pytest.raises(McApiError):
            await client.add_shopping_recipe(42, "1")
        assert cloud.violations == []
    with_cloud(monkeypatch, scenario)


def test_ci_clicks_through_the_panel_in_a_real_home_assistant():
    jobs = yaml.safe_load((ROOT / ".github/workflows/tests.yml").read_text())["jobs"]
    assert any("tools/panel_ha_playwright.py" in step.get("run", "") for step in jobs["relay-browser"]["steps"])
