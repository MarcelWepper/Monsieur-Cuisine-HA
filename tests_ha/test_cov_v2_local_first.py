"""HA harness tests for v2.0 Monsieur Cooking Local-First mode, KitchenStore, McCoverView, notes/ratings, and Lidl sync."""
from __future__ import annotations

from datetime import date
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest

from homeassistant.auth.permissions import PolicyPermissions
from homeassistant.config_entries import SOURCE_USER
from homeassistant.core import Context, HomeAssistant
from homeassistant.data_entry_flow import FlowResultType
from homeassistant.exceptions import HomeAssistantError, Unauthorized
from homeassistant.setup import async_setup_component
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.monsieur_cuisine_cloud.const import CONF_MODE, CONF_REGION, DOMAIN, MODE_LOCAL
from custom_components.monsieur_cuisine_cloud.http import McCoverView
from custom_components.monsieur_cuisine_cloud.kitchen_store import (
    KitchenStore,
    LocalMcClient,
    read_cover_bytes,
    save_cover_bytes,
    sync_from_lidl,
)
from custom_components.monsieur_cuisine_cloud.mcbridge.client import McApiError
from custom_components.monsieur_cuisine_cloud.recipe_panel import run_command


def _conn(user: SimpleNamespace) -> SimpleNamespace:
    out: list[object] = []
    return SimpleNamespace(
        user=user,
        context=lambda _msg: Context(user_id=user.id),
        send_result=lambda _mid, res: out.append(res),
        results=out,
    )


async def test_config_flow_local_mode_and_setup_unload(hass: HomeAssistant) -> None:
    assert await async_setup_component(hass, "http", {})
    flow = await hass.config_entries.flow.async_init(DOMAIN, context={"source": SOURCE_USER})
    assert flow["type"] is FlowResultType.FORM
    res = await hass.config_entries.flow.async_configure(flow["flow_id"], {CONF_REGION: "LOCAL"})
    assert res["type"] is FlowResultType.CREATE_ENTRY
    assert res["title"] == "Monsieur Cooking"
    assert res["data"] == {CONF_MODE: MODE_LOCAL, CONF_REGION: "LOCAL"}

    await hass.async_block_till_done()
    entry = res["result"]
    assert "store" in entry.runtime_data
    assert "live" not in entry.runtime_data
    assert isinstance(entry.runtime_data["client"], LocalMcClient)

    # Duplicate local kitchen aborts
    flow2 = await hass.config_entries.flow.async_init(DOMAIN, context={"source": SOURCE_USER})
    res2 = await hass.config_entries.flow.async_configure(flow2["flow_id"], {CONF_REGION: "LOCAL"})
    assert res2["type"] is FlowResultType.ABORT
    assert res2["reason"] == "already_configured"

    # Unload cleanly
    assert await hass.config_entries.async_unload(entry.entry_id)


async def test_local_client_crud_lists_planner_covers_notes_and_sync(hass: HomeAssistant) -> None:
    assert await async_setup_component(hass, "http", {})
    entry = MockConfigEntry(
        domain=DOMAIN,
        title="Monsieur Cooking",
        unique_id="local_kitchen_2",
        data={CONF_MODE: MODE_LOCAL, CONF_REGION: "LOCAL"},
    )
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()

    client: LocalMcClient = entry.runtime_data["client"]
    store: KitchenStore = entry.runtime_data["store"]

    assert client.localized("en-US").language == "en-US"
    assert await client.get_devices() == []
    assert await client.get_shopping_list() == {"shoppingListRecipes": [], "shoppingListCustomItems": []}
    assert await client.search_catalog("soup", 1) == {"recipes": [], "totalPage": 1}

    # Cover upload + McCoverView
    media_id = await client.upload_cover(b"\xff\xd8\xff\xe0testjpeg", "details")
    assert isinstance(media_id, int)
    cid = await save_cover_bytes(hass, b"\xff\xd8\xff\xe0testjpeg")
    assert await read_cover_bytes(hass, cid) == b"\xff\xd8\xff\xe0testjpeg"
    assert await read_cover_bytes(hass, "../escape") is None

    view = McCoverView()
    req = SimpleNamespace(app={"hass": hass})
    resp_ok = await view.get(req, cid)
    assert resp_ok.status == 200 and resp_ok.body == b"\xff\xd8\xff\xe0testjpeg"
    resp_404 = await view.get(req, "0" * 24)
    assert resp_404.status == 404

    # Recipe CRUD
    created = await client.create_recipe({"name": "Käse-Lauch-Suppe", "detailsImage": media_id, "thumbnail": media_id})
    rid = created["id"]
    assert created["detailsImage"].startswith("/api/monsieur_cuisine_cloud/cover/")
    assert (await client.list_own_recipes(query="lauch"))["total"] == 1
    assert (await client.get_recipe(rid))["name"] == "Käse-Lauch-Suppe"
    assert (await client.get_recipe_for_display(rid))["id"] == rid
    updated = await client.update_recipe(rid, {"name": "Cremige Lauchsuppe", "detailsImage": media_id})
    assert updated["name"] == "Cremige Lauchsuppe"
    with pytest.raises(McApiError):
        await client.get_own_recipe(999999)
    with pytest.raises(McApiError):
        await client.update_recipe(999999, {"name": "X"})

    # Lists & Favourites
    created_list = await client.create_custom_list("Abendessen")
    lid = created_list["created_list"]["id"]
    assert len(await client.list_custom_lists()) == 2
    await client.rename_custom_list(lid, "Schnell")
    await client.add_recipes_to_list([rid], list_id=lid)
    assert (await client.bookmark_memberships())[rid] == [0, lid]
    assert len(await client.favorite_recipes()) == 1
    assert (await client.list_recipes_in_list(lid))["total"] == 1
    await client.remove_recipes_from_list([rid], list_id=lid)
    assert (await client.list_recipes_in_list(lid))["total"] == 0
    await client.remove_recipes_from_list([rid], list_id=0)
    assert await client.favorite_recipes() == []
    await client.delete_custom_list(lid)

    for bad_call in (
        client.create_custom_list(""),
        client.rename_custom_list(0, "x"),
        client.rename_custom_list(999, "x"),
        client.delete_custom_list(0),
        client.delete_custom_list(999),
        client.list_recipes_in_list(999),
        client.add_recipes_to_list([], 0),
        client.add_recipes_to_list([rid], 999),
        client.remove_recipes_from_list([], 0),
        client.remove_recipes_from_list([rid], 999),
    ):
        with pytest.raises(ValueError):
            await bad_call

    # Weekly planner
    p = await client.plan_recipe(rid, date(2026, 12, 20))
    got = await client.get_weekly_planner("2026-12-19 00:00:00", "2026-12-21 23:59:59")
    assert len(got["weeklyPlanner"]) == 1
    await client.change_planned([{"id": p["id"], "plannedTime": "2026-12-21 00:00:00", "status": True}])
    await client.change_planned([{"id": p["id"], "status": False}])
    assert (await client.get_weekly_planner("2026-12-19 00:00:00", "2026-12-22 23:59:59"))["weeklyPlanner"] == []

    # Notes, ratings, cook history + panel WS actions
    admin = SimpleNamespace(id="u-adm", name="Admin", is_admin=True, permissions=PolicyPermissions({}, None))
    non_admin = SimpleNamespace(id="u-usr", name="User", is_admin=False, permissions=PolicyPermissions({}, None))
    c = _conn(admin)
    await run_command(hass, c, {"id": 1, "action": "recipe_note_set", "account": entry.entry_id, "recipe_id": rid, "note": "17 Min., mehr Knoblauch", "rating": 5})
    assert c.results[-1]["rating"] == 5
    await run_command(hass, c, {"id": 2, "action": "recipe_note_get", "account": entry.entry_id, "recipe_id": rid})
    assert c.results[-1]["note"] == "17 Min., mehr Knoblauch"
    await store.record_cook(rid, "Cremige Lauchsuppe")
    await run_command(hass, c, {"id": 3, "action": "cook_history", "account": entry.entry_id})
    assert c.results[-1]["history"][0]["recipe_id"] == rid
    assert str(rid) in await store.all_notes()
    with pytest.raises(ValueError):
        await store.set_note(rid, rating=9)
    with pytest.raises(Unauthorized):
        await run_command(hass, _conn(non_admin), {"id": 4, "action": "recipe_note_set", "account": entry.entry_id, "recipe_id": rid, "note": "x"})
    with pytest.raises(HomeAssistantError):
        await run_command(hass, c, {"id": 5, "action": "recipe_note_get", "account": entry.entry_id})

    # Secondary sync from Lidl preserves local notes
    remote = SimpleNamespace(
        list_own_recipes=AsyncMock(side_effect=[
            {"total": 35, "recipes": [{"id": 500, "name": "Lidl Curry", "lastUpdated": "2026-12-12"}]},
            {"total": 35, "recipes": [{"id": 501, "name": "Lidl Pasta", "lastUpdated": "2026-12-12"}]},
        ])
    )
    synced = await sync_from_lidl(store, remote)  # type: ignore[arg-type]
    assert synced["synced_recipes"] == 2
    assert (await store.get_note(rid))["note"] == "17 Min., mehr Knoblauch"

    # Delete recipe cleans up
    await client.delete_recipe(rid)
    with pytest.raises(McApiError):
        await client.get_own_recipe(rid)


async def test_reconfigure_local_upgrade_and_disconnect(hass: HomeAssistant) -> None:
    """A Local Kitchen entry can connect Lidl later, and a Lidl entry can disconnect back to Local."""
    from unittest.mock import patch
    from homeassistant import config_entries
    from pytest_homeassistant_custom_component.common import MockConfigEntry
    from custom_components.monsieur_cuisine_cloud.const import (
        CONF_JWT, CONF_MODE, CONF_REGION, CONF_SYNC_MODE, MODE_LIDL, MODE_LOCAL,
        SYNC_MODE_LOCAL_PRIMARY,
    )

    assert await async_setup_component(hass, "http", {})
    entry = MockConfigEntry(
        domain=DOMAIN,
        version=2,
        unique_id="local_kitchen",
        title="Monsieur Cooking",
        data={CONF_MODE: MODE_LOCAL, CONF_REGION: "LOCAL"},
    )
    entry.add_to_hass(hass)

    # Upgrade Local -> Lidl via reconfigure
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": config_entries.SOURCE_RECONFIGURE, "entry_id": entry.entry_id}
    )
    assert result["type"] is FlowResultType.FORM
    result = await hass.config_entries.flow.async_configure(result["flow_id"], {CONF_REGION: "DE"})
    assert result["type"] is FlowResultType.MENU

    # Complete the login directly via _complete helper
    flow = hass.config_entries.flow._progress[result["flow_id"]]
    with patch.object(hass.config_entries, "async_reload", new=AsyncMock()):
        done = await flow._complete({
            "jwt": "jwt-123",
            "companion_app_id": "comp-1",
            "lidl_refresh_token": "ref-1",
            "user": {"id": 999, "displayName": "Marcel"},
        })
    assert done["type"] is FlowResultType.ABORT
    assert done["reason"] == "reconfigure_successful"
    assert entry.data[CONF_MODE] == MODE_LIDL
    assert entry.data[CONF_JWT] == "jwt-123"
    assert entry.unique_id == "999"
    assert entry.options[CONF_SYNC_MODE] == SYNC_MODE_LOCAL_PRIMARY

    # Disconnect Lidl -> Local via reconfigure
    res2 = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": config_entries.SOURCE_RECONFIGURE, "entry_id": entry.entry_id}
    )
    with patch.object(hass.config_entries, "async_reload", new=AsyncMock()):
        done2 = await hass.config_entries.flow.async_configure(res2["flow_id"], {CONF_REGION: "LOCAL"})
    assert done2["type"] is FlowResultType.ABORT
    assert done2["reason"] == "reconfigure_successful"
    assert entry.data[CONF_MODE] == MODE_LOCAL
    assert CONF_JWT not in entry.data


async def test_options_sync_step_and_local_primary_adapter(hass: HomeAssistant) -> None:
    """Options flow exposes Primary Source & Sync and LidlSyncAdapter respects local_primary."""
    from types import SimpleNamespace
    from unittest.mock import patch
    from pytest_homeassistant_custom_component.common import MockConfigEntry
    from custom_components.monsieur_cuisine_cloud.const import (
        CONF_MODE, CONF_REGION, CONF_SYNC_MODE, MODE_LIDL, MODE_LOCAL,
        SYNC_MODE_LIDL_PRIMARY, SYNC_MODE_LOCAL_PRIMARY,
    )
    from custom_components.monsieur_cuisine_cloud.kitchen_store import KitchenStore, LidlSyncAdapter

    # Local entry options menu omits Smart-only pair/wake
    local_entry = MockConfigEntry(
        domain=DOMAIN, version=2, unique_id="local_kitchen",
        data={CONF_MODE: MODE_LOCAL, CONF_REGION: "LOCAL"},
    )
    local_entry.add_to_hass(hass)
    opt = await hass.config_entries.options.async_init(local_entry.entry_id)
    assert opt["type"] is FlowResultType.MENU
    assert "sync" in opt["menu_options"]
    assert "pair" not in opt["menu_options"]

    opt = await hass.config_entries.options.async_configure(opt["flow_id"], {"next_step_id": "sync"})
    assert opt["type"] is FlowResultType.FORM
    # Local accounts have no source choice any more; connecting them later syncs (local_primary).
    opt = await hass.config_entries.options.async_configure(opt["flow_id"], {})
    assert opt["type"] is FlowResultType.CREATE_ENTRY
    assert local_entry.options[CONF_SYNC_MODE] == SYNC_MODE_LOCAL_PRIMARY

    # LidlSyncAdapter with overwrite_local=False preserves local edits and imports new remote recipes
    store = KitchenStore(hass, "sync_test")
    data = await store._ensure()
    data["recipes"]["10"] = {"id": 10, "name": "My Local Version", "lastUpdated": "2026-12-12"}
    await store._save()
    remote = SimpleNamespace(
        list_own_recipes=AsyncMock(return_value={
            "total": 2,
            "recipes": [
                {"id": 10, "name": "Remote Overwrite", "lastUpdated": "2026-12-13"},
                {"id": 20, "name": "New Remote Dish", "lastUpdated": "2026-12-13"},
            ],
        })
    )
    adapter = LidlSyncAdapter(remote)  # type: ignore[arg-type]
    stats = await adapter.pull(store, overwrite_local=False)
    assert stats == {"synced_recipes": 1, "total_remote": 2}
    assert (await store._ensure())["recipes"]["10"]["name"] == "My Local Version"
    assert (await store._ensure())["recipes"]["20"]["name"] == "New Remote Dish"

    # Lidl entry sync_now in options flow triggers sync_from_lidl
    lidl_entry = MockConfigEntry(
        domain=DOMAIN, version=2, unique_id="777",
        data={CONF_MODE: MODE_LIDL, CONF_REGION: "DE"},
    )
    lidl_entry.add_to_hass(hass)
    lidl_entry.runtime_data = {"store": store, "client": remote}
    with patch("custom_components.monsieur_cuisine_cloud.smart_setup.loaded_runtimes",
               return_value={lidl_entry.entry_id: lidl_entry.runtime_data}):
        lopt = await hass.config_entries.options.async_init(lidl_entry.entry_id)
        lopt = await hass.config_entries.options.async_configure(lopt["flow_id"], {"next_step_id": "sync"})
        lopt = await hass.config_entries.options.async_configure(
            lopt["flow_id"], {"advanced": {CONF_SYNC_MODE: SYNC_MODE_LIDL_PRIMARY}, "sync_now": True}
        )
    assert lopt["type"] is FlowResultType.CREATE_ENTRY
    assert (await store._ensure())["recipes"]["10"]["name"] == "Remote Overwrite"


async def test_chat_send_with_photo_uses_vision_and_tool_hint(hass: HomeAssistant) -> None:
    """Sending a photo in chat_send analyzes it via AI Task and injects tool guidance."""
    import base64
    import io
    from types import SimpleNamespace
    from unittest.mock import patch
    from PIL import Image
    from homeassistant.core import Context
    from custom_components.monsieur_cuisine_cloud.chat import chat_command
    from custom_components.monsieur_cuisine_cloud.pantry_index import analyze_chat_photo

    buf = io.BytesIO()
    Image.new("RGB", (64, 64), (200, 100, 50)).save(buf, format="PNG")
    data_url = "data:image/png;base64," + base64.b64encode(buf.getvalue()).decode()

    with patch(
        "custom_components.monsieur_cuisine_cloud.pantry_index._run_vision_task",
        new=AsyncMock(return_value="Ingredients: Zucchini, Feta, Sahne"),
    ):
        summary = await analyze_chat_photo(hass, Context(), data_url, user_text="Was kochen?", language="de-DE")
    assert "Zucchini" in summary

    captured: list[str] = []

    async def fake_converse(hass_, prompt, conv_id, ctx, **kwargs):
        captured.append(prompt)
        return SimpleNamespace(
            conversation_id="conv-1",
            response=SimpleNamespace(
                speech={"plain": {"speech": "Ich schaue nach passenden Rezepten."}},
                response_type=SimpleNamespace(value="action_done"),
            ),
        )

    user = SimpleNamespace(id="u1")
    with (
        patch("custom_components.monsieur_cuisine_cloud.pantry_index._run_vision_task",
              new=AsyncMock(return_value="Ingredients: Zucchini, Feta")),
        patch("custom_components.monsieur_cuisine_cloud.chat._converse", side_effect=fake_converse),
    ):
        chat = await chat_command(
            hass, user, Context(),
            {"action": "chat_send", "text": "Reste finden", "image": data_url, "language": "de"},
        )
    assert chat["messages"][0]["text"] == "📷 Reste finden"
    assert "Ingredients: Zucchini, Feta" in captured[0]
    assert "find_recipes_by_ingredients" in captured[0]
