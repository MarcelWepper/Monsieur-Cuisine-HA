"""Statements in the guides that were once wrong stay corrected (H017)."""
import json
import re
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


def test_released_specs_are_not_called_open() -> None:
    released = (ROOT / "CHANGELOG.md").read_text(encoding="utf-8").partition("\n## [2.")[2]
    numbers = set(re.findall(r"\bH\d{3}\b", released)) | {f"H{n:03}" for n in range(1, 11)}
    assert {"H001", "H011", "H016"} <= numbers
    index = (ROOT / "specs/README.md").read_text(encoding="utf-8").splitlines()
    for number in sorted(numbers):
        folder = next((ROOT / "specs").glob(f"{number}-*"))
        for name in ("spec.md", "state.md"):
            text = _text(f"specs/{folder.name}/{name}")
            for phrase in ("Status: draft", "not yet merged", "not committed"):
                assert phrase not in text, f"{folder.name}/{name}: {phrase}"
        row = next(line for line in index if line.startswith(f"| {number} |"))
        assert not row.endswith("| Draft |"), row


def _keys(node: dict, path: str = "") -> set[str]:
    found: set[str] = set()
    for key, value in node.items():
        found |= _keys(value, f"{path}{key}.") if isinstance(value, dict) else {path + key}
    return found


def test_the_source_strings_and_translations_have_the_same_keys() -> None:
    texts = {name: json.loads((COMPONENT / name).read_text(encoding="utf-8"))
             for name in ("strings.json", "translations/en.json", "translations/de.json")}
    assert texts["strings.json"] == texts["translations/en.json"]
    assert _keys(texts["translations/en.json"]) == _keys(texts["translations/de.json"])


def test_code_comments_name_only_documents_that_exist() -> None:
    gone = ("docs/api.md", "claude/api.md", "anmeldung-und-live.md", "befund-schritttext.md")
    for path in COMPONENT.rglob("*.py"):
        text = path.read_text(encoding="utf-8")
        for name in gone:
            assert name not in text, f"{path.name}: {name}"
