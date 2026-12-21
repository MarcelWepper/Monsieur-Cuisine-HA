"""CI workflows pin third-party actions to commit SHAs and default to read-only permissions (H016)."""
import re
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
WORKFLOWS = sorted((ROOT / ".github" / "workflows").glob("*.yml"))
USES = re.compile(r"^\s*-?\s*uses:\s*(\S+)", re.M)
SHA = re.compile(r"^[^@\s]+@[0-9a-f]{40}$")


def test_there_are_workflows() -> None:
    assert len(WORKFLOWS) >= 4


def test_every_action_is_pinned_to_a_commit_sha() -> None:
    for path in WORKFLOWS:
        for ref in USES.findall(path.read_text()):
            assert SHA.match(ref), f"{path.name}: {ref} is not pinned to a commit SHA"


def test_every_workflow_defaults_to_read_only() -> None:
    for path in WORKFLOWS:
        doc = yaml.safe_load(path.read_text())
        assert doc.get("permissions") == {"contents": "read"}, path.name


def test_only_the_release_job_may_write() -> None:
    for path in WORKFLOWS:
        doc = yaml.safe_load(path.read_text())
        for name, job in doc["jobs"].items():
            granted = job.get("permissions", {})
            if granted.get("contents") == "write":
                assert (path.name, name) == ("release.yml", "release")


def test_dependabot_watches_actions_and_pip() -> None:
    config = yaml.safe_load((ROOT / ".github" / "dependabot.yml").read_text())
    assert {u["package-ecosystem"] for u in config["updates"]} == {"github-actions", "pip"}


def test_the_bluetooth_pin_of_the_ha_job_stays() -> None:
    assert "habluetooth==7.3.0" in (ROOT / ".github" / "workflows" / "tests.yml").read_text()
