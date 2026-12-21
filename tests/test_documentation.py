"""Statements in the guides that were once wrong stay corrected (H017)."""
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
COMPONENT = ROOT / "custom_components/monsieur_cuisine_cloud"


def _text(name: str) -> str:
    return " ".join((ROOT / name).read_text(encoding="utf-8").split())


def test_the_cover_url_is_described_as_public_only() -> None:
    for name, word in (("strings.json", "Public"), ("translations/en.json", "Public"),
                       ("translations/de.json", "Öffentliche")):
        services = json.loads((COMPONENT / name).read_text(encoding="utf-8"))["services"]
        description = services["set_recipe_cover"]["fields"]["image_url"]["description"]
        assert description.startswith(word), name
    assert "including LAN addresses" not in _text("README.md")


def test_the_guides_have_no_superseded_statements() -> None:
    superseded = {
        "docs/FUNKTIONSWEISE.md": ("nur lesend", "noch nicht aktiv", "alle 30 Minuten"),
        "docs/EINRICHTUNG.md": ("nur lesend", "Anmeldung **nötig**"),
        "docs/HOW-IT-WORKS.md": ("every 30 minutes", "writes recipes only"),
        "docs/SETUP.md": ("It is **required**",),
    }
    for name, phrases in superseded.items():
        for phrase in phrases:
            assert phrase not in _text(name), f"{name}: {phrase}"


def test_the_readme_names_the_local_kitchen_and_the_sync_menu() -> None:
    readme = _text("README.md")
    options = json.loads((COMPONENT / "translations/en.json").read_text(encoding="utf-8"))["options"]["step"]
    assert "Local Kitchen" in readme
    assert f"**Configure → {options['init']['menu_options']['sync']}**" in readme
    assert f"Select **{options['sync_connected']['data']['disconnect_firebase']}** and submit" in readme


def test_agent_instructions_have_no_superseded_facts() -> None:
    for name in ("AGENTS.md", "skills/monsieur-cuisine-recipes/SKILL.md"):
        assert "white recipe title" not in _text(name), name
    agents = _text("AGENTS.md")
    assert "not yet verified live" not in agents
    assert "Planner, Bot." in agents
