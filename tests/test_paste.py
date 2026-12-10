"""Reading the sign-in code from pasted text (sign-in without the browser helper)."""
import sys
from pathlib import Path

sys.path.append(str(Path(__file__).resolve().parents[1] / "custom_components" / "monsieur_cuisine_cloud"))

from paste import code_from_paste  # noqa: E402

CODE = "8F2A9C41D7E3B6A0C5F1E9D2B7A4C3E0F6D1A8B9C2E7F4A3D0B5C6E1F9A2D7C4"
STATE = "eyJmaWQiOiIwMUFCQyIsImNiIjoiaHR0cDovL2hhIiwicyI6InRvayJ9"
URL = f"lidl-com.monsieur-cuisine.Companion://login/prod?code={CODE}&scope=openid&state={STATE}&session_state=x"


def test_full_address():
    assert code_from_paste(URL) == (CODE, STATE)


def test_chrome_console_line():
    line = f"Failed to launch '{URL}' because the scheme does not have a registered handler."
    assert code_from_paste(line) == (CODE, STATE)


def test_location_header_line():
    assert code_from_paste(f"location: {URL}\n") == (CODE, STATE)


def test_only_the_code():
    assert code_from_paste(f"  {CODE}  ") == (CODE, None)


def test_url_encoded_state():
    assert code_from_paste(f"?code={CODE}&state=abc%3D")[1] == "abc="


def test_rejects_unrelated_text():
    assert code_from_paste("") == (None, None)
    assert code_from_paste("https://accounts.lidl.com/connect/authorize?client_id=x") == (None, None)
    assert code_from_paste("hello") == (None, None)
    assert code_from_paste("code=short") == (None, None)
