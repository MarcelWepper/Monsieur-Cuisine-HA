"""Read the sign-in code from what the user pasted (sign-in without the browser helper).

After the Lidl sign-in the browser is sent to the app address
``lidl-com.monsieur-cuisine.Companion://login/prod?code=…&state=…``. A browser
cannot open it, but its developer tools show it: in the Network tab as the
``location`` header of the last ``accounts.lidl.com`` request, and in Chrome's
Console as "Failed to launch '…'". The user may paste the whole address, the
header line, the console line or just the code.
"""
from __future__ import annotations

from typing import Any

import base64
import json
import re
import urllib.parse

CONF_PASTE = "redirect"

# OAuth codes and states use URL-safe characters; real Lidl codes are long.
_CODE_CHARS = re.compile(r"^[A-Za-z0-9._~\-]{16,}$")
_PARAMS = re.compile(r"(?:^|[?&#\s'\"])(code|state)=([^&\s'\"#]+)")


def code_from_paste(text: str) -> tuple[str | None, str | None]:
    """Return ``(code, state)`` from pasted text; ``(None, None)`` if no code is found."""
    text = (text or "").strip()
    if not text:
        return None, None
    found = {name: urllib.parse.unquote(value) for name, value in _PARAMS.findall(text)}
    if code := found.get("code"):
        return (code if _CODE_CHARS.match(code) else None), found.get("state")
    # Only the code itself was pasted.
    if _CODE_CHARS.match(text) and "=" not in text:
        return text, None
    return None, None


def decode_state(state: str) -> dict[str, Any]:
    """Decode the ``state`` this integration sent to Lidl (base64url JSON)."""
    pad = state + "=" * (-len(state) % 4)
    decoded: dict[str, Any] = json.loads(base64.urlsafe_b64decode(pad.encode()).decode())
    return decoded
