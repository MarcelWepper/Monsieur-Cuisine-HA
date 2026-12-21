"""A saved Firebase sync address that is not an allowed host is never contacted and is reported (H011 FR-04)."""
from unittest.mock import AsyncMock, patch

from homeassistant.core import HomeAssistant
from homeassistant.helpers import issue_registry as ir
from homeassistant.setup import async_setup_component

from custom_components.monsieur_cuisine_cloud.const import DOMAIN
from custom_components.monsieur_cuisine_cloud.sync_url_issue import remove_sync_url_issue, sync_url_issue


def _issue(hass: HomeAssistant, entry):
    return ir.async_get(hass).async_get_issue(DOMAIN, f"sync_url_refused_{entry.entry_id}")


async def test_a_refused_address_raises_a_notice_and_a_good_one_removes_it(
    hass: HomeAssistant, config_entry
) -> None:
    config_entry.add_to_hass(hass)
    hass.config_entries.async_update_entry(
        config_entry, options={**config_entry.options, "firebase_sync_url": "https://evil.example/haSyncDelta"})
    sync_url_issue(hass, config_entry)
    assert _issue(hass, config_entry) is not None
    hass.config_entries.async_update_entry(
        config_entry,
        options={**config_entry.options, "firebase_sync_url": "https://europe-west3-demo.cloudfunctions.net/haSyncDelta"})
    sync_url_issue(hass, config_entry)
    assert _issue(hass, config_entry) is None


async def test_an_empty_address_has_no_notice_and_unload_removes_a_notice(
    hass: HomeAssistant, config_entry
) -> None:
    config_entry.add_to_hass(hass)
    sync_url_issue(hass, config_entry)
    assert _issue(hass, config_entry) is None
    hass.config_entries.async_update_entry(
        config_entry, options={**config_entry.options, "firebase_sync_url": "http://10.0.0.5/haSyncDelta"})
    sync_url_issue(hass, config_entry)
    assert _issue(hass, config_entry) is not None
    remove_sync_url_issue(hass, config_entry)
    assert _issue(hass, config_entry) is None


async def test_no_request_leaves_for_a_refused_saved_address(
    hass: HomeAssistant, config_entry, mock_cloud
) -> None:
    assert await async_setup_component(hass, "http", {})
    config_entry.add_to_hass(hass)
    hass.config_entries.async_update_entry(
        config_entry,
        options={**config_entry.options, "firebase_sync_url": "https://evil.example/haSyncDelta",
                 "firebase_connector_token": "hh.conn.secret"})
    with patch("aiohttp.ClientSession.post", new=AsyncMock()) as post:
        assert await hass.config_entries.async_setup(config_entry.entry_id)
        await hass.async_block_till_done()
    assert post.await_count == 0
    assert _issue(hass, config_entry) is not None
