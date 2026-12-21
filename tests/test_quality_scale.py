"""quality_scale.yaml states one valid status per rule and lists the one open item."""
from pathlib import Path

import yaml

FILE = Path(__file__).resolve().parents[1] / "custom_components" / "monsieur_cuisine_cloud" / "quality_scale.yaml"
RULES = yaml.safe_load(FILE.read_text())["rules"]


def _status(value) -> str:
    return value if isinstance(value, str) else value["status"]


def test_every_rule_has_a_valid_status() -> None:
    assert RULES
    assert {_status(value) for value in RULES.values()} <= {"done", "todo", "exempt"}


def test_an_exempt_or_open_rule_explains_itself() -> None:
    for name, value in RULES.items():
        if _status(value) != "done":
            assert isinstance(value, dict) and value.get("comment"), name


def test_the_only_open_rule_is_dependency_transparency() -> None:
    open_rules = {name for name, value in RULES.items() if _status(value) == "todo"}
    assert open_rules == {"dependency-transparency"}
