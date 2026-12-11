"""Setup, unload, diagnostics and the first config flow step in a real Home Assistant."""
from __future__ import annotations

import json

from homeassistant.config_entries import SOURCE_USER, ConfigEntryState
from homeassistant.core import HomeAssistant
from homeassistant.data_entry_flow import FlowResultType
from homeassistant.helpers import entity_registry as er
from homeassistant.setup import async_setup_component

from custom_components.monsieur_cuisine_cloud.const import DOMAIN
from custom_components.monsieur_cuisine_cloud.diagnostics import async_get_config_entry_diagnostics


async def test_setup_and_unload(hass: HomeAssistant, config_entry, mock_cloud) -> None:
    assert await async_setup_component(hass, "http", {})  # the sign-in callback view needs it
    config_entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(config_entry.entry_id)
    await hass.async_block_till_done()

    assert config_entry.state is ConfigEntryState.LOADED
    assert config_entry.runtime_data["coordinator"].data["own_recipes"] == 3
    mock_cloud["live_start"].assert_called_once()

    registry = er.async_get(hass)
    unique_ids = {e.unique_id for e in er.async_entries_for_config_entry(registry, config_entry.entry_id)}
    assert f"{config_entry.entry_id}_own_recipes" in unique_ids
    assert f"{config_entry.entry_id}_shopping_list" in unique_ids
    assert f"{config_entry.entry_id}_weekly_planner" in unique_ids
    assert hass.services.has_service(DOMAIN, "send_recipe")

    assert await hass.config_entries.async_unload(config_entry.entry_id)
    await hass.async_block_till_done()
    assert config_entry.state is ConfigEntryState.NOT_LOADED
    mock_cloud["live_stop"].assert_awaited_once()


async def test_diagnostics_are_redacted(hass: HomeAssistant, config_entry, mock_cloud) -> None:
    assert await async_setup_component(hass, "http", {})
    config_entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(config_entry.entry_id)
    await hass.async_block_till_done()

    diag = await async_get_config_entry_diagnostics(hass, config_entry)
    text = json.dumps(diag)
    for secret in ("secret-jwt-value", "companion-1", "user-1", "smart-1"):
        assert secret not in text
    assert diag["account_poll"]["devices"] == {"device_1": {"modelName": "MC3.0", "iotConnectionStatus": "CONNECT"}}


async def test_user_flow_starts_with_region_choice(hass: HomeAssistant) -> None:
    assert await async_setup_component(hass, "http", {})
    result = await hass.config_entries.flow.async_init(DOMAIN, context={"source": SOURCE_USER})
    assert result["type"] is FlowResultType.FORM
    assert result["step_id"] == "user"
    assert "region" in result["data_schema"].schema
    region = next(key for key in result["data_schema"].schema if key == "region")
    assert region.default() == "DE"


async def test_action_without_loaded_account_raises_translated_error(hass: HomeAssistant) -> None:
    import pytest
    from homeassistant.exceptions import ServiceValidationError

    assert await async_setup_component(hass, "http", {})
    assert await async_setup_component(hass, DOMAIN, {})
    assert hass.services.has_service(DOMAIN, "send_recipe")
    with pytest.raises(ServiceValidationError) as err:
        await hass.services.async_call(DOMAIN, "send_recipe", {"recipe": {"name": "Soup"}, "dry_run": True},
                                       blocking=True, return_response=True)
    assert err.value.translation_key == "account_not_loaded"


IPHONE = ("Mozilla/5.0 (iPhone; CPU iPhone OS 18_1 like Mac OS X) AppleWebKit/605.1.15 "
          "(KHTML, like Gecko) Version/18.1 Mobile/15E148 Safari/604.1")
MAC_CHROME = ("Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 "
              "(KHTML, like Gecko) Chrome/142.0.0.0 Safari/537.36")


async def test_open_website_stops_phones_and_forwards_desktop(hass: HomeAssistant, hass_client_no_auth) -> None:
    assert await async_setup_component(hass, "http", {})
    await hass.config.async_update(internal_url="http://ha.example:8123")
    result = await hass.config_entries.flow.async_init(DOMAIN, context={"source": SOURCE_USER})
    result = await hass.config_entries.flow.async_configure(result["flow_id"], {"region": "DE"})
    assert result["type"] is FlowResultType.MENU
    result = await hass.config_entries.flow.async_configure(result["flow_id"], {"next_step_id": "login"})
    assert result["type"] is FlowResultType.EXTERNAL_STEP
    # The frontend drops anything but absolute http(s) URLs in an external step.
    assert result["url"].startswith("http://ha.example:8123/api/monsieur_cuisine_cloud/start?flow=")
    assert result["description_placeholders"]["url"] == result["url"]
    start = result["url"].removeprefix("http://ha.example:8123")

    client = await hass_client_no_auth()
    phone = await client.get(start, headers={"User-Agent": IPHONE, "Accept-Language": "de-DE"})
    assert phone.status == 200
    page = await phone.text()
    assert "Bitte am Computer anmelden" in page
    assert "accounts.lidl.com" not in page  # a phone never gets the one-time sign-in link

    desktop = await client.get(start, headers={"User-Agent": MAC_CHROME})
    assert desktop.status == 200
    page = await desktop.text()
    assert "https://accounts.lidl.com/connect/authorize" in page
    assert "location.replace(target)" in page

    wrong = await client.get(start.split("&s=")[0] + "&s=wrong", headers={"User-Agent": MAC_CHROME})
    assert "accounts.lidl.com" not in await wrong.text()

    hass.config_entries.flow.async_abort(result["flow_id"])


SAFARI_MAC = ("Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/605.1.15 "
              "(KHTML, like Gecko) Version/18.1 Safari/605.1.15")
CODE = "8F2A9C41D7E3B6A0C5F1E9D2B7A4C3E0F6D1A8B9C2E7F4A3D0B5C6E1F9A2D7C4"


async def test_sign_in_by_pasting_the_address(hass: HomeAssistant, hass_client_no_auth, mock_cloud) -> None:
    from unittest.mock import AsyncMock, patch
    from urllib.parse import parse_qs, urlparse

    assert await async_setup_component(hass, "http", {})
    await hass.config.async_update(internal_url="http://ha.example:8123")
    flow = hass.config_entries.flow
    result = await flow.async_init(DOMAIN, context={"source": SOURCE_USER})
    result = await flow.async_configure(result["flow_id"], {"region": "DE"})
    assert result["type"] is FlowResultType.MENU
    result = await flow.async_configure(result["flow_id"], {"next_step_id": "login_manual"})
    assert result["type"] is FlowResultType.FORM and result["step_id"] == "login_manual"
    link = result["description_placeholders"]["url"]
    assert link.startswith("http://ha.example:8123/api/monsieur_cuisine_cloud/start?") and "m=1" in link

    # Pasting by hand works in any desktop browser, so Safari is forwarded too.
    client = await hass_client_no_auth()
    page = await (await client.get(link.removeprefix("http://ha.example:8123"),
                                   headers={"User-Agent": SAFARI_MAC})).text()
    assert "const chromium = true ||" in page and "accounts.lidl.com" in page

    lidl = hass.data[DOMAIN]["flow_starts"][result["flow_id"]]
    state = parse_qs(urlparse(lidl).query)["state"][0]

    result = await flow.async_configure(result["flow_id"], {"redirect": "hello"})
    assert result["errors"] == {"redirect": "paste_invalid"}
    other = "eyJmaWQiOiJvdGhlciIsInMiOiJ4In0"
    result = await flow.async_configure(result["flow_id"], {"redirect": f"?code={CODE}&state={other}"})
    assert result["errors"] == {"redirect": "paste_other_attempt"}

    login = AsyncMock(return_value={"jwt": "jwt-1", "user": {"id": 42, "displayName": "Marcel"},
                                    "companion_app_id": "companion-1", "lidl_refresh_token": "r"})
    console = (f"Failed to launch 'lidl-com.monsieur-cuisine.Companion://login/prod?code={CODE}"
               f"&scope=openid&state={state}' because the scheme does not have a registered handler.")
    with patch("custom_components.monsieur_cuisine_cloud.config_flow.login_with_code", login):
        result = await flow.async_configure(result["flow_id"], {"redirect": console})
        await hass.async_block_till_done()
        assert result["type"] is FlowResultType.FORM and result["step_id"] == "wake"
        result = await flow.async_configure(result["flow_id"], {"wake_smart": False})
        await hass.async_block_till_done()
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["result"].options["wake_smart"] is False
    assert result["title"] == "Marcel"
    assert login.await_args.args[1] == CODE
    assert result["result"].data["region"] == "DE"


async def test_unpaired_smart_gets_a_repair_notice(hass: HomeAssistant, config_entry, mock_cloud) -> None:
    from homeassistant.helpers import issue_registry as ir

    assert await async_setup_component(hass, "http", {})
    config_entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(config_entry.entry_id)
    await hass.async_block_till_done()
    issue_id = f"smart_not_paired_{config_entry.entry_id}_smart-1"
    issue = ir.async_get(hass).async_get_issue(DOMAIN, issue_id)
    assert issue is not None and issue.translation_key == "smart_not_paired"

    # Paired: the next poll removes the notice.
    hass.config_entries.async_update_entry(config_entry, data={
        **config_entry.data, "smart_pairings": {"smart-1": {"companion_id": "companion-1", "token": "t"}}})
    await config_entry.runtime_data["coordinator"].async_refresh()
    await hass.async_block_till_done()
    assert ir.async_get(hass).async_get_issue(DOMAIN, issue_id) is None


async def test_send_recipe_private_generates_default_cover(hass: HomeAssistant, config_entry, mock_cloud) -> None:
    import struct
    from unittest.mock import AsyncMock, patch
    import pytest
    from homeassistant.exceptions import HomeAssistantError, ServiceValidationError

    assert await async_setup_component(hass, "http", {})
    config_entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(config_entry.entry_id)
    await hass.async_block_till_done()

    def jpeg_size(data: bytes) -> tuple[int, int]:
        pos = 2
        while pos < len(data) - 2:
            marker = data[pos + 1]
            length = struct.unpack(">H", data[pos + 2:pos + 4])[0]
            if marker == 0xC0:
                height, width = struct.unpack(">HH", data[pos + 5:pos + 9])
                return width, height
            pos += 2 + length
        raise AssertionError("No SOF0 marker found")

    recipe = {
        "name": "Tomato soup",
        "prepTime": "PT10M",
        "totalTime": "PT25M",
        "recipeIngredient": ["500 g tomatoes"],
        "recipeInstructions": ["Cook 10 min / 100 °C / speed 2."],
    }
    uploads: list[tuple[str, bytes]] = []
    saved: dict = {}

    async def fake_upload(image: bytes, role: str) -> int:
        uploads.append((role, image))
        return 501 if role == "details" else 502

    async def fake_create(payload: dict) -> dict:
        saved.clear()
        saved.update(payload, id=77, status="draft")
        return {"id": 77, "status": "draft"}

    async def fake_update(rid: int, payload: dict) -> dict:
        saved.update(payload, id=rid)
        return dict(saved)

    async def fake_get(rid: int) -> dict:
        return dict(saved)

    client = config_entry.runtime_data["client"]
    with (
        patch.object(client, "upload_cover", side_effect=fake_upload),
        patch.object(client, "create_recipe", side_effect=fake_create),
        patch.object(client, "update_recipe", side_effect=fake_update),
        patch.object(client, "get_own_recipe", side_effect=fake_get),
    ):
        with pytest.raises(ServiceValidationError) as needs_new:
            await hass.services.async_call(
                DOMAIN, "send_recipe", {"recipe": recipe, "recipe_id": 10, "private": True},
                blocking=True, return_response=True,
            )
        assert needs_new.value.translation_key == "private_needs_new_recipe"

        with pytest.raises(HomeAssistantError) as needs_times:
            await hass.services.async_call(
                DOMAIN, "send_recipe",
                {"recipe": {k: v for k, v in recipe.items() if k != "prepTime"}, "private": True},
                blocking=True, return_response=True,
            )
        assert needs_times.value.translation_key == "recipe_times_required"
        assert uploads == []

        result = await hass.services.async_call(
            DOMAIN, "send_recipe", {"recipe": recipe, "private": True},
            blocking=True, return_response=True,
        )

    assert result["recipe_id"] == 77
    assert result["status"] == "private-publish"
    assert [role for role, _ in uploads] == ["details", "thumbnail"]
    assert jpeg_size(uploads[0][1]) == (1560, 945)
    assert jpeg_size(uploads[1][1]) == (780, 473)
    assert saved["detailsImage"] == {
        "landscapeMediaId": 501, "portraitMediaId": None,
        "portraitIsAiGenerated": False, "landscapeIsAiGenerated": False,
    }
    assert saved["thumbnail"] == {
        "landscapeMediaId": 502, "portraitMediaId": None,
        "portraitIsAiGenerated": False, "landscapeIsAiGenerated": False,
    }


async def test_recipe_list_services(hass: HomeAssistant, config_entry, mock_cloud) -> None:
    from unittest.mock import patch

    assert await async_setup_component(hass, "http", {})
    config_entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(config_entry.entry_id)
    await hass.async_block_till_done()

    client = config_entry.runtime_data["client"]
    lists_state = [{"id": 0, "name": "default", "seqNo": 0}]

    async def fake_request(method: str, path: str, *, params=None, json=None):
        if path == "api/v1/bookmarks/customList" and method == "GET":
            return {"customFavoritesLists": list(lists_state)}
        if path == "api/v1/bookmarks/customList" and method == "POST":
            new_id = max(item["id"] for item in lists_state) + 1
            lists_state.append({"id": new_id, "name": json[0]["name"], "seqNo": json[0]["seqNo"]})
            return {"customFavoritesLists": list(lists_state)}
        if path == "api/v1/bookmarks/customList" and method == "PUT":
            for item in lists_state:
                if item["id"] == json[0]["listId"]:
                    item["name"] = json[0]["name"]
            return {"customFavoritesLists": list(lists_state)}
        if path == "api/v1/bookmarks/customList" and method == "DELETE":
            lists_state[:] = [item for item in lists_state if item["id"] != json[0]["listId"]]
            return {"customFavoritesLists": list(lists_state)}
        if path.startswith("api/v2/bookmarks/recipe/details"):
            return {"currentPage": 1, "totalPage": 1, "total": 1, "bookmarks": [{"translationId": 9001}]}
        if path == "api/v2/bookmarks/recipe" and method in ("POST", "PUT"):
            return {"bookmarkItem": json["bookmarkItem"]}
        raise AssertionError(f"Unexpected bookmark call: {method} {path}")

    async def fake_encrypted(method: str, path: str, *, params=None, body=None):
        # The companion app's encrypted routes (APK: CompanionAppUserApiService).
        if path == "api/encrypt/v1/bookmarks/customList" and method == "PUT":
            for item in lists_state:
                if item["id"] == body[0]["listId"]:
                    item["name"] = body[0]["name"]
            return None
        if path.startswith("api/encrypt/v3/bookmarks/recipe/details"):
            assert params["filters[listId]"] == 1
            return {"currentPage": 1, "totalPage": 1, "total": 1, "bookmarks": [{"translationId": 9001}]}
        if path == "api/encrypt/v3/bookmarks/recipe" and method == "PUT":
            return {"bookmarkItem": body["bookmarkItem"]}
        raise AssertionError(f"Unexpected encrypted call: {method} {path}")

    with patch.object(client, "_request_bookmarks", side_effect=fake_request), \
            patch.object(client, "_request_encrypted", side_effect=fake_encrypted):
        created = await hass.services.async_call(
            DOMAIN, "create_recipe_list", {"name": "Mittagessen"},
            blocking=True, return_response=True,
        )
        assert created["created_list"]["id"] == 1
        assert created["created_list"]["name"] == "Mittagessen"

        listed = await hass.services.async_call(
            DOMAIN, "list_recipe_lists", {},
            blocking=True, return_response=True,
        )
        assert [item["name"] for item in listed["lists"]] == ["default", "Mittagessen"]

        renamed = await hass.services.async_call(
            DOMAIN, "rename_recipe_list", {"list_id": 1, "name": "Abendessen"},
            blocking=True, return_response=True,
        )
        assert renamed["lists"][1]["name"] == "Abendessen"

        added = await hass.services.async_call(
            DOMAIN, "add_recipes_to_list", {"list_id": 1, "translation_ids": [9001]},
            blocking=True, return_response=True,
        )
        assert added == {"list_id": 1, "translation_ids": [9001]}

        in_list = await hass.services.async_call(
            DOMAIN, "list_recipes_in_list", {"list_id": 1},
            blocking=True, return_response=True,
        )
        assert in_list["total"] == 1
        assert in_list["recipes"][0]["translation_id"] == 9001

        removed = await hass.services.async_call(
            DOMAIN, "remove_recipes_from_list", {"list_id": 1, "translation_ids": [9001]},
            blocking=True, return_response=True,
        )
        assert removed == {"list_id": 1, "translation_ids": [9001]}

        deleted = await hass.services.async_call(
            DOMAIN, "delete_recipe_list", {"list_id": 1},
            blocking=True, return_response=True,
        )
        assert [item["id"] for item in deleted["lists"]] == [0]


async def test_recipe_actions_run_the_panel_commands(hass: HomeAssistant, config_entry, mock_cloud) -> None:
    from unittest.mock import AsyncMock, patch

    assert await async_setup_component(hass, "http", {})
    config_entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(config_entry.entry_id)
    await hass.async_block_till_done()
    for name in ("search_recipes", "get_recipe", "save_recipe", "delete_recipe", "repair_recipe",
                 "get_shopping_list", "add_to_shopping_list", "clear_shopping_list", "get_weekly_planner"):
        assert hass.services.has_service(DOMAIN, name)

    base = "custom_components.monsieur_cuisine_cloud.mcbridge.client.McClient"
    own = {"total": 1, "recipes": [{"id": 7, "title": "Käse-Lauch-Suppe", "status": "private-publish"}]}
    with patch(f"{base}.list_own_recipes", AsyncMock(return_value=own)):
        found = await hass.services.async_call(DOMAIN, "search_recipes", {"query": "lauch"},
                                               blocking=True, return_response=True)
    assert [item["id"] for item in found["items"]] == [7]

    shopping = await hass.services.async_call(DOMAIN, "get_shopping_list", {}, blocking=True, return_response=True)
    assert "version" in shopping

    with patch(f"{base}.clear_shopping_list", AsyncMock()) as clear:
        assert await hass.services.async_call(DOMAIN, "clear_shopping_list", {}, blocking=True,
                                              return_response=True) == {"done": True}
    clear.assert_awaited_once()
