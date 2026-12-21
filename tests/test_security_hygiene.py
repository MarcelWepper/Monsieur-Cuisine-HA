"""Small safety rules that need no Home Assistant (H015)."""
import importlib.util
import os
import stat
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def _cli():
    spec = importlib.util.spec_from_file_location("mc_cli_under_test", ROOT / "tools" / "mc_cli.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_the_secrets_file_is_created_private(tmp_path) -> None:
    target = tmp_path / "secrets.json"
    _cli()._write_private(target, '{"refresh_token": "placeholder"}')
    assert target.read_text() == '{"refresh_token": "placeholder"}'
    assert stat.S_IMODE(os.stat(target).st_mode) == 0o600


def test_an_existing_loose_secrets_file_is_tightened_and_rewritten(tmp_path) -> None:
    target = tmp_path / "secrets.json"
    target.write_text("old")
    target.chmod(0o644)
    _cli()._write_private(target, "new")
    assert target.read_text() == "new"
    assert stat.S_IMODE(os.stat(target).st_mode) == 0o600


def test_the_crypto_module_names_the_protocol_constraint_and_has_no_placeholder() -> None:
    text = (ROOT / "custom_components/monsieur_cuisine_cloud/mcbridge/crypto.py").read_text()
    assert "HIER DEN" not in text and "Platzhalter" not in text
    assert "PKCS1v15" in text and "without a MAC" in text


def test_the_tools_name_no_private_address() -> None:
    for name in ("mc_cli.py", "grpc_status.py"):
        assert "192.168." not in (ROOT / "tools" / name).read_text()
