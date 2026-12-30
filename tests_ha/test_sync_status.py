"""Sync step of the options flow: connection status first, manual fields under "Erweitert".

Existing entries (sync_mode, address, token already saved) must keep working.
"""
from __future__ import annotations

from unittest.mock import AsyncMock, patch

from homeassistant.data_entry_flow import FlowResultType
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.monsieur_cuisine_cloud.const import (
    CONF_FIREBASE_TOKEN,
    CONF_FIREBASE_URL,
    CONF_MODE,
    CONF_REGION,
    CONF_SYNC_MODE,
    DOMAIN,
    MODE_LOCAL,
    SYNC_MODE_LOCAL_ONLY,
    SYNC_MODE_LOCAL_PRIMARY,
)
from custom_components.monsieur_cuisine_cloud.kitchen_store import KitchenStore
from custom_components.monsieur_cuisine_cloud.mcbridge.auth import McAuthError

FB_URL = "https://europe-west3-ihatecooking.cloudfunctions.net/haSyncDelta"
FB_TOKEN = "hh_secret_1.conn_2.raw_secret_token_xyz"


def _entry(options: dict) -> MockConfigEntry:
    return MockConfigEntry(
        domain=DOMAIN,
        version=2,
        unique_id=f"sync_status_{len(options)}",
        title="Monsieur Cooking",
        data={CONF_MODE: MODE_LOCAL, CONF_REGION: "LOCAL"},
        options=options,
    )


async def _open_sync(hass, entry):
    entry.add_to_hass(hass)
    flow = await hass.config_entries.options.async_init(entry.entry_id)
    return await hass.config_entries.options.async_configure(flow["flow_id"], {"next_step_id": "sync"})


def _top_level_keys(form) -> set[str]:
    return {str(key) for key in form["data_schema"].schema}


async def test_not_connected_shows_one_next_step_and_hides_manual_fields_under_advanced(hass) -> None:
    form = await _open_sync(hass, _entry({CONF_SYNC_MODE: SYNC_MODE_LOCAL_ONLY}))

    assert form["type"] is FlowResultType.FORM
    assert form["step_id"] == "sync"
    keys = _top_level_keys(form)
    assert "advanced" in keys
    assert CONF_FIREBASE_URL not in keys
    assert CONF_FIREBASE_TOKEN not in keys


async def test_connected_shows_status_without_address_or_key(hass) -> None:
    form = await _open_sync(hass, _entry({
        CONF_SYNC_MODE: SYNC_MODE_LOCAL_PRIMARY,
        CONF_FIREBASE_URL: FB_URL,
        CONF_FIREBASE_TOKEN: FB_TOKEN,
    }))

    assert form["type"] is FlowResultType.FORM
    assert form["step_id"] == "sync_never"
    keys = _top_level_keys(form)
    assert keys == {"sync_firebase_now", "disconnect_firebase"}
    assert FB_TOKEN not in str(form)
    assert FB_URL not in str(form)


async def test_connected_disconnect_clears_address_and_key_and_keeps_mode(hass) -> None:
    entry = _entry({
        CONF_SYNC_MODE: SYNC_MODE_LOCAL_ONLY,
        CONF_FIREBASE_URL: FB_URL,
        CONF_FIREBASE_TOKEN: FB_TOKEN,
    })
    form = await _open_sync(hass, entry)

    done = await hass.config_entries.options.async_configure(
        form["flow_id"], {"disconnect_firebase": True},
    )

    assert done["type"] is FlowResultType.CREATE_ENTRY
    assert CONF_FIREBASE_URL not in entry.options
    assert CONF_FIREBASE_TOKEN not in entry.options
    assert entry.options[CONF_SYNC_MODE] == SYNC_MODE_LOCAL_ONLY


async def test_connected_save_without_disconnect_keeps_everything(hass) -> None:
    entry = _entry({
        CONF_SYNC_MODE: SYNC_MODE_LOCAL_PRIMARY,
        CONF_FIREBASE_URL: FB_URL,
        CONF_FIREBASE_TOKEN: FB_TOKEN,
    })
    form = await _open_sync(hass, entry)

    done = await hass.config_entries.options.async_configure(form["flow_id"], {})

    assert done["type"] is FlowResultType.CREATE_ENTRY
    assert entry.options[CONF_FIREBASE_URL] == FB_URL
    assert entry.options[CONF_FIREBASE_TOKEN] == FB_TOKEN
    assert entry.options[CONF_SYNC_MODE] == SYNC_MODE_LOCAL_PRIMARY


async def test_manual_fields_are_read_from_the_advanced_section(hass) -> None:
    entry = _entry({CONF_SYNC_MODE: SYNC_MODE_LOCAL_ONLY})
    form = await _open_sync(hass, entry)

    bad = await hass.config_entries.options.async_configure(
        form["flow_id"],
        {"advanced": {CONF_FIREBASE_URL: "http://bad.local", CONF_FIREBASE_TOKEN: "bad"}},
    )

    assert bad["type"] is FlowResultType.FORM
    # The frontend shows no error at a field inside a section (H032).
    assert bad["errors"] == {"base": "firebase_url_invalid"}
    section = next(value for key, value in bad["data_schema"].schema.items() if key == "advanced")
    assert section.options["collapsed"] is False


async def test_section_input_saves_address_and_key(hass) -> None:
    entry = _entry({CONF_SYNC_MODE: SYNC_MODE_LOCAL_ONLY})
    form = await _open_sync(hass, entry)

    done = await hass.config_entries.options.async_configure(
        form["flow_id"],
        {"advanced": {CONF_FIREBASE_URL: FB_URL, CONF_FIREBASE_TOKEN: FB_TOKEN}},
    )

    assert done["type"] is FlowResultType.CREATE_ENTRY
    assert entry.options[CONF_FIREBASE_URL] == FB_URL
    assert entry.options[CONF_FIREBASE_TOKEN] == FB_TOKEN


async def test_paused_connection_says_so_and_can_be_restarted(hass) -> None:
    entry = _entry({
        CONF_SYNC_MODE: SYNC_MODE_LOCAL_ONLY,
        CONF_FIREBASE_URL: FB_URL,
        CONF_FIREBASE_TOKEN: FB_TOKEN,
    })
    form = await _open_sync(hass, entry)

    assert form["step_id"] == "sync_paused"
    assert "resume_firebase" in _top_level_keys(form)

    done = await hass.config_entries.options.async_configure(form["flow_id"], {"resume_firebase": True})

    assert done["type"] is FlowResultType.CREATE_ENTRY
    assert entry.options[CONF_SYNC_MODE] == SYNC_MODE_LOCAL_PRIMARY
    assert entry.options[CONF_FIREBASE_URL] == FB_URL


async def test_local_account_connected_by_hand_never_stays_paused(hass) -> None:
    entry = _entry({})
    form = await _open_sync(hass, entry)

    done = await hass.config_entries.options.async_configure(
        form["flow_id"],
        {"advanced": {CONF_FIREBASE_URL: FB_URL, CONF_FIREBASE_TOKEN: FB_TOKEN}},
    )

    assert done["type"] is FlowResultType.CREATE_ENTRY
    assert entry.options[CONF_SYNC_MODE] == SYNC_MODE_LOCAL_PRIMARY


async def test_a_new_connection_sends_everything_again(hass) -> None:
    """The next automatic sync must not start at the time of the last one with another household (H032)."""
    entry = _entry({CONF_SYNC_MODE: SYNC_MODE_LOCAL_PRIMARY})
    store = KitchenStore(hass, entry.entry_id)
    (await store._ensure())["firebase_sync"]["last_sync_ms"] = 1_700_000_000_000
    with patch(f"custom_components.{DOMAIN}.smart_setup.loaded_runtimes", return_value={entry.entry_id: {"store": store}}):
        form = await _open_sync(hass, entry)
        done = await hass.config_entries.options.async_configure(
            form["flow_id"], {"advanced": {CONF_FIREBASE_URL: FB_URL, CONF_FIREBASE_TOKEN: FB_TOKEN}})

    assert done["type"] is FlowResultType.CREATE_ENTRY
    assert (await store._ensure())["firebase_sync"]["last_sync_ms"] == 0


async def test_an_expired_session_does_not_break_the_lidl_sync_form(hass) -> None:
    entry = MockConfigEntry(domain=DOMAIN, version=2, data={CONF_MODE: "lidl", CONF_REGION: "DE"})
    runtime = {"store": KitchenStore(hass, entry.entry_id), "client": None}
    with (patch(f"custom_components.{DOMAIN}.smart_setup.loaded_runtimes", return_value={entry.entry_id: runtime}),
          patch(f"custom_components.{DOMAIN}.kitchen_store.sync_from_lidl",
                new=AsyncMock(side_effect=McAuthError("withdrawn")))):
        form = await _open_sync(hass, entry)
        answer = await hass.config_entries.options.async_configure(form["flow_id"], {"sync_now": True})

    assert answer["errors"] == {"base": "lidl_sync_failed"}
