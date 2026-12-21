"""The sign-in dialog in Home Assistant's own harness: set-up, duplicates, errors, reauth, reconfigure."""
from __future__ import annotations

from unittest.mock import AsyncMock, patch
from urllib.parse import parse_qs, urlparse

import pytest
from homeassistant.config_entries import SOURCE_USER
from homeassistant.core import HomeAssistant
from homeassistant.data_entry_flow import FlowResultType
from homeassistant.setup import async_setup_component

from custom_components.monsieur_cuisine_cloud.const import DOMAIN
from custom_components.monsieur_cuisine_cloud.mcbridge.auth import McAuthError

CODE = "8F2A9C41D7E3B6A0C5F1E9D2B7A4C3E0F6D1A8B9C2E7F4A3D0B5C6E1F9A2D7C4"
LOGIN = "custom_components.monsieur_cuisine_cloud.config_flow.login_with_code"


def _result(user_id: int | str = 42) -> dict:
    return {"jwt": f"jwt-{user_id}", "user": {"id": user_id, "displayName": "Marcel"},
            "companion_app_id": "companion-1", "lidl_refresh_token": "r"}


async def _paste(hass: HomeAssistant, flow_id: str) -> None:
    """The manual route, up to the point where the pasted address has been handed in."""
    flow = hass.config_entries.flow
    state = parse_qs(urlparse(hass.data[DOMAIN]["flow_starts"][flow_id]).query)["state"][0]
    console = (f"Failed to launch 'lidl-com.monsieur-cuisine.Companion://login/prod?code={CODE}"
               f"&scope=openid&state={state}' because the scheme does not have a registered handler.")
    return await flow.async_configure(flow_id, {"redirect": console})


async def _to_paste_form(hass: HomeAssistant, result: dict, region: str | None = "DE") -> dict:
    flow = hass.config_entries.flow
    if region:
        result = await flow.async_configure(result["flow_id"], {"region": region})
    assert result["type"] is FlowResultType.MENU
    result = await flow.async_configure(result["flow_id"], {"next_step_id": "login_manual"})
    assert result["type"] is FlowResultType.FORM and result["step_id"] == "login_manual"
    return result


@pytest.fixture(autouse=True)
async def http(hass: HomeAssistant):
    assert await async_setup_component(hass, "http", {})
    await hass.config.async_update(internal_url="http://ha.example:8123")


async def test_the_second_sign_in_of_an_account_is_refused(hass: HomeAssistant, config_entry, mock_cloud) -> None:
    config_entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(config_entry.entry_id)  # unique_id user-1
    hass.config_entries.async_update_entry(config_entry, unique_id="42")
    result = await hass.config_entries.flow.async_init(DOMAIN, context={"source": SOURCE_USER})
    result = await _to_paste_form(hass, result)
    with patch(LOGIN, AsyncMock(return_value=_result(42))):
        result = await _paste(hass, result["flow_id"])
        await hass.async_block_till_done()
    assert result["type"] is FlowResultType.ABORT and result["reason"] == "already_configured"


@pytest.mark.parametrize(("error", "reason"), [(McAuthError("denied"), "invalid_auth"), (OSError("down"), "cannot_connect")])
async def test_a_failed_code_ends_with_a_reason(hass: HomeAssistant, error, reason) -> None:
    result = await hass.config_entries.flow.async_init(DOMAIN, context={"source": SOURCE_USER})
    result = await _to_paste_form(hass, result)
    with patch(LOGIN, AsyncMock(side_effect=error)):
        result = await _paste(hass, result["flow_id"])
        await hass.async_block_till_done()
    assert result["type"] is FlowResultType.ABORT and result["reason"] == reason


async def test_the_wake_step_asks_for_the_plug(hass: HomeAssistant) -> None:
    result = await hass.config_entries.flow.async_init(DOMAIN, context={"source": SOURCE_USER})
    result = await _to_paste_form(hass, result)
    with patch(LOGIN, AsyncMock(return_value=_result())):
        result = await _paste(hass, result["flow_id"])
        await hass.async_block_till_done()
    assert result["step_id"] == "wake"
    result = await hass.config_entries.flow.async_configure(result["flow_id"], {"wake_smart": True})
    assert result["type"] is FlowResultType.FORM and result["errors"] == {"wake_switch": "wake_no_switch"}
    result = await hass.config_entries.flow.async_configure(result["flow_id"], {"wake_smart": False})
    assert result["type"] is FlowResultType.CREATE_ENTRY


async def test_reauth_refreshes_the_same_account_only(hass: HomeAssistant, config_entry, mock_cloud) -> None:
    config_entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(config_entry.entry_id)
    flow = hass.config_entries.flow

    # Another Lidl account is refused and writes nothing into the entry.
    result = await config_entry.start_reauth_flow(hass)
    assert result["type"] is FlowResultType.FORM and result["step_id"] == "reauth_confirm"
    result = await flow.async_configure(result["flow_id"], {})
    result = await _to_paste_form(hass, result, region=None)
    with patch(LOGIN, AsyncMock(return_value=_result(99))):
        result = await _paste(hass, result["flow_id"])
        await hass.async_block_till_done()
    assert result["type"] is FlowResultType.ABORT and result["reason"] == "reauth_account_mismatch"
    assert config_entry.data["jwt"] == "secret-jwt-value"

    # The same account gets new tokens.
    result = await config_entry.start_reauth_flow(hass)
    result = await flow.async_configure(result["flow_id"], {})
    result = await _to_paste_form(hass, result, region=None)
    with patch(LOGIN, AsyncMock(return_value=_result("user-1"))):
        result = await _paste(hass, result["flow_id"])
        await hass.async_block_till_done()
    assert result["type"] is FlowResultType.ABORT and result["reason"] == "reauth_successful"
    assert config_entry.data["jwt"] == "jwt-user-1"


async def test_reconfigure_changes_the_region_after_signing_in_again(hass: HomeAssistant, config_entry, mock_cloud) -> None:
    config_entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(config_entry.entry_id)
    flow = hass.config_entries.flow
    result = await config_entry.start_reconfigure_flow(hass)
    assert result["type"] is FlowResultType.FORM and result["step_id"] == "reconfigure"
    result = await _to_paste_form(hass, result, region="CY")
    with patch(LOGIN, AsyncMock(return_value=_result("user-1"))):
        result = await _paste(hass, result["flow_id"])
        await hass.async_block_till_done()
    assert result["type"] is FlowResultType.ABORT and result["reason"] == "reconfigure_successful"
    assert config_entry.data["region"] == "CY"


async def test_without_an_address_the_dialog_stops_before_lidl(hass: HomeAssistant) -> None:
    from homeassistant.helpers.network import NoURLAvailableError

    flow = hass.config_entries.flow
    for choice in ("login", "login_manual"):
        with patch("custom_components.monsieur_cuisine_cloud.config_flow.get_url", side_effect=NoURLAvailableError):
            result = await flow.async_init(DOMAIN, context={"source": SOURCE_USER})
            result = await flow.async_configure(result["flow_id"], {"region": "DE"})
            result = await flow.async_configure(result["flow_id"], {"next_step_id": choice})
        assert result["type"] is FlowResultType.ABORT and result["reason"] == "no_url"


async def test_the_browser_helper_hands_the_code_back(hass: HomeAssistant) -> None:
    flow = hass.config_entries.flow
    result = await flow.async_init(DOMAIN, context={"source": SOURCE_USER})
    result = await flow.async_configure(result["flow_id"], {"region": "DE"})
    result = await flow.async_configure(result["flow_id"], {"next_step_id": "login"})
    assert result["type"] is FlowResultType.EXTERNAL_STEP
    with patch(LOGIN, AsyncMock(return_value=_result())):
        result = await flow.async_configure(result["flow_id"], {"code": CODE})
        await hass.async_block_till_done()
        assert result["type"] is FlowResultType.EXTERNAL_STEP_DONE
        result = await flow.async_configure(result["flow_id"])
    assert result["type"] is FlowResultType.FORM and result["step_id"] == "wake"
    hass.config_entries.flow.async_abort(result["flow_id"])


async def test_an_unreadable_state_in_the_paste_is_refused(hass: HomeAssistant) -> None:
    flow = hass.config_entries.flow
    result = await flow.async_init(DOMAIN, context={"source": SOURCE_USER})
    result = await _to_paste_form(hass, result)
    result = await flow.async_configure(result["flow_id"], {"redirect": f"?code={CODE}&state=%%%not-base64"})
    assert result["errors"] == {"redirect": "paste_other_attempt"}
    hass.config_entries.flow.async_abort(result["flow_id"])


async def test_finishing_without_a_sign_in_result_aborts(hass: HomeAssistant) -> None:
    from custom_components.monsieur_cuisine_cloud.config_flow import McConfigFlow

    flow = McConfigFlow()
    flow.hass, flow.flow_id, flow.handler, flow.context = hass, "flow-x", DOMAIN, {}
    result = await flow.async_step_finish()
    assert result["type"] is FlowResultType.ABORT and result["reason"] == "invalid_auth"


async def test_the_sign_in_state_token_has_sixteen_random_bytes(hass: HomeAssistant) -> None:
    from custom_components.monsieur_cuisine_cloud.config_flow import McConfigFlow

    assert await async_setup_component(hass, "http", {})
    hass.config.internal_url = "http://ha.test:8123"
    flow = McConfigFlow()
    flow.hass = hass
    flow.flow_id = "flow-state"
    flow._region = "DE"
    with patch("custom_components.monsieur_cuisine_cloud.config_flow.secrets.token_urlsafe",
               wraps=__import__("secrets").token_urlsafe) as token:
        assert flow._new_state()
    token.assert_called_once_with(16)
    stored, language = hass.data[DOMAIN]["flow_tokens"]["flow-state"]
    assert len(stored) == 22 and language == "de-DE"
