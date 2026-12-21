"""Regression tests for what the 2026-12-21 review verified as good (finding 10), so later changes cannot weaken it."""
from __future__ import annotations

import json
from pathlib import Path
from types import SimpleNamespace

import pytest
from homeassistant.core import HomeAssistant
from homeassistant.setup import async_setup_component

from custom_components.monsieur_cuisine_cloud import skills
from custom_components.monsieur_cuisine_cloud.device_switch import refusal
from custom_components.monsieur_cuisine_cloud.diagnostics import async_get_config_entry_diagnostics
from custom_components.monsieur_cuisine_cloud.http import McCoverView
from custom_components.monsieur_cuisine_cloud.kitchen_store import read_cover_bytes
from custom_components.monsieur_cuisine_cloud.recipe_fetch import address_allowed


@pytest.mark.parametrize("host", [
    "127.0.0.1", "10.0.0.5", "192.168.1.5", "169.254.169.254", "::1", "fe80::1", "fec0::1",
    "::ffff:10.0.0.1", "::ffff:127.0.0.1", "64:ff9b::a00:1", "224.0.0.1", "not-an-address",
])
def test_the_address_guard_refuses_private_mapped_nat64_and_site_local(host: str) -> None:
    assert address_allowed(host) is False


@pytest.mark.parametrize("host", ["8.8.8.8", "93.184.216.34", "2606:4700:4700::1111", "::ffff:8.8.8.8"])
def test_the_address_guard_allows_public_addresses(host: str) -> None:
    assert address_allowed(host) is True


def test_the_cover_view_requires_a_logged_in_user() -> None:
    assert McCoverView.requires_auth is True


@pytest.mark.parametrize("cover_id", ["", "../secret", "a" * 23, "a" * 25, "G" * 24, "a" * 24 + ".jpg", "..%2f" + "a" * 20])
async def test_a_cover_id_must_be_24_hex_characters(hass: HomeAssistant, cover_id: str) -> None:
    assert await read_cover_bytes(hass, cover_id) is None


@pytest.mark.parametrize("slug", ["../x", "a/b", "a\\b", "", "-start", "UP CASE", "x" * 60, "a.b"])
def test_a_skill_name_cannot_traverse_paths(slug: str) -> None:
    with pytest.raises(ValueError):
        skills.valid_slug(slug)


def test_a_skill_path_outside_the_skills_folder_is_refused(tmp_path: Path) -> None:
    root = tmp_path / "skills"
    root.mkdir()
    outside = tmp_path / "other" / "SKILL.md"
    outside.parent.mkdir()
    outside.write_text("x")
    with pytest.raises(ValueError):
        skills._safe_resolve(root, outside)
    link = root / "evil"
    link.symlink_to(outside.parent)
    with pytest.raises(ValueError):
        skills._safe_resolve(root, link / "SKILL.md")
    assert skills._safe_resolve(root, root / "ok" / "SKILL.md") == (root / "ok" / "SKILL.md").resolve()


@pytest.mark.parametrize(("entity", "allowed", "action", "expected"), [
    ("light.kitchen", [], "on", "not_allowed"),
    ("light.kitchen", ["light.kitchen"], "on", None),
    ("lock.front_door", ["lock.front_door"], "on", "not_switchable"),
    ("climate.heater", ["climate.heater"], "on", "not_switchable"),
    ("switch.heater_plug", ["switch.heater_plug"], "on", "heating_never_on"),
    ("switch.heater_plug", ["switch.heater_plug"], "off", None),
])
def test_relay_switch_jobs_stay_inside_the_allowlist(entity: str, allowed: list[str], action: str, expected: str | None) -> None:
    assert refusal(entity, entity, allowed, action) == expected


async def test_diagnostics_redact_tokens_and_identifiers(hass: HomeAssistant, config_entry, mock_cloud) -> None:
    assert await async_setup_component(hass, "http", {})
    config_entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(config_entry.entry_id)
    await hass.async_block_till_done()
    text = json.dumps(await async_get_config_entry_diagnostics(hass, config_entry), default=str)
    for secret in ("secret-jwt-value", "companion-1", "user-1"):
        assert secret not in text, secret
