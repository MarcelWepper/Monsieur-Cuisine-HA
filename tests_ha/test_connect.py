"""Connecting IHateCooking from the /mc-connect page."""

from unittest.mock import AsyncMock, patch

from homeassistant.core import HomeAssistant
from homeassistant.setup import async_setup_component

from custom_components.monsieur_cuisine_cloud.connect import COMMAND, DEFAULT_SYNC_URL
from custom_components.monsieur_cuisine_cloud.firebase_sync import FirebaseAuthError

TOKEN = "household.connector.secret"
SYNC = "custom_components.monsieur_cuisine_cloud.connect.sync_with_firebase"


async def _client(hass, config_entry, hass_ws_client, token=None):
    assert await async_setup_component(hass, "http", {})
    assert await async_setup_component(hass, "websocket_api", {})
    config_entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(config_entry.entry_id)
    await hass.async_block_till_done()
    return await hass_ws_client(hass, token) if token else await hass_ws_client(hass)


async def test_connect_stores_the_token_and_reloads(
    hass: HomeAssistant, config_entry, mock_cloud, hass_ws_client
) -> None:
    client = await _client(hass, config_entry, hass_ws_client)
    with patch(SYNC, AsyncMock()) as sync, patch.object(hass.config_entries, "async_schedule_reload") as reload:
        await client.send_json_auto_id({"type": COMMAND, "token": TOKEN})
        result = await client.receive_json()
    assert result["success"]
    assert sync.await_args.args[2:] == (DEFAULT_SYNC_URL, TOKEN)
    assert config_entry.options["firebase_connector_token"] == TOKEN
    assert config_entry.options["firebase_sync_url"] == DEFAULT_SYNC_URL
    reload.assert_called_once_with(config_entry.entry_id)


async def test_connect_keeps_the_old_settings_when_rejected(
    hass: HomeAssistant, config_entry, mock_cloud, hass_ws_client
) -> None:
    client = await _client(hass, config_entry, hass_ws_client)
    with patch(SYNC, AsyncMock(side_effect=FirebaseAuthError("no"))):
        await client.send_json_auto_id({"type": COMMAND, "token": TOKEN})
        result = await client.receive_json()
    assert result["error"]["code"] == "rejected"
    assert "firebase_connector_token" not in config_entry.options
    await client.send_json_auto_id({"type": COMMAND, "token": "nonsense"})
    assert (await client.receive_json())["error"]["code"] == "invalid_token"


async def test_connect_needs_an_admin(
    hass: HomeAssistant, config_entry, mock_cloud, hass_ws_client, hass_read_only_access_token
) -> None:
    client = await _client(hass, config_entry, hass_ws_client, hass_read_only_access_token)
    with patch(SYNC, AsyncMock()) as sync:
        await client.send_json_auto_id({"type": COMMAND, "token": TOKEN})
        result = await client.receive_json()
    assert result["error"]["code"] == "unauthorized"
    sync.assert_not_awaited()


async def test_connect_replaces_a_refused_saved_address_with_the_default(
    hass: HomeAssistant, config_entry, mock_cloud, hass_ws_client
) -> None:
    client = await _client(hass, config_entry, hass_ws_client)
    hass.config_entries.async_update_entry(
        config_entry, options={**config_entry.options, "firebase_sync_url": "https://evil.example/haSyncDelta"})
    with patch(SYNC, AsyncMock()) as sync, patch.object(hass.config_entries, "async_schedule_reload"):
        await client.send_json_auto_id({"type": COMMAND, "token": TOKEN})
        result = await client.receive_json()
    assert result["success"]
    assert sync.await_args.args[2] == DEFAULT_SYNC_URL
    assert config_entry.options["firebase_sync_url"] == DEFAULT_SYNC_URL
