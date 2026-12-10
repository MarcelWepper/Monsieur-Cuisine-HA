# Notes for coding agents

Home Assistant custom integration for the Lidl Monsieur Cuisine Smart, domain
`monsieur_cuisine_cloud`. Based on MrVain74/ha-monsieur-cuisine (MIT); upstream PRs #6–#10
are merged. Owner: Marcel (@MarcelWepper). Write commits and docs in English.

## Layout

- `custom_components/monsieur_cuisine_cloud/`: the integration.
  - `mcbridge/`: cloud protocol library without Home Assistant imports. It covers the
    Lidl sign-in, the Tecpal API, the gRPC live status and the recipe translator.
  - `www/`: panels. `pairing.js` pairs a Smart by QR code; `recipes.js` is the recipe
    panel. `jsQR` is vendored.
  - `runtime.py`: `entry.runtime_data` and `loaded_runtimes()`.
  - `paste.py`: reads the sign-in code that a user pasted.
  - `pairing_issue.py`: repair notice for an unpaired Smart.
  - `quality_scale.yaml`: status of each Home Assistant quality-scale rule.
- `tests/`: unit tests with Home Assistant stubbed out.
- `tests_ha/`: tests in Home Assistant's own harness.
- `tests/ha_runtime_smoke.py`: smoke test against a local cloud fixture.
- `browser-helper/`: optional Chrome extension for sign-in.

## Test

```bash
python3 -m venv .venv && .venv/bin/pip install pytest aiohttp cryptography grpcio pyyaml jinja2
.venv/bin/python -m pytest tests -q
uv venv -p 3.14 .havenv && uv pip install -p .havenv/bin/python pytest-homeassistant-custom-component grpcio cryptography pyyaml jinja2
.havenv/bin/python -m pytest tests_ha -q -o asyncio_mode=auto
.havenv/bin/python tests/ha_runtime_smoke.py
```

Some stubbed tests (`tests/test_redeem_once.py`, `tests/test_reauth.py`) load
`config_flow.py` by rewriting its relative imports by hand. A new module imported
from `config_flow.py` must also be stubbed or loaded there.

## Release

1. Bump `version` in `manifest.json` and add a `CHANGELOG.md` entry at the top.
2. Commit and push to `main`. Wait for the Tests, hassfest and HACS checks to pass.
3. Tag `vX.Y.Z` and push the tag. The Release workflow checks that the tag matches the
   manifest and uses the CHANGELOG section as release notes.
4. Install on Marcel's Home Assistant: Marketplace (HACS) repository id `1491353449`,
   first `update_information`, then `download` with the version.
5. The new version only loads after a Home Assistant restart. **Ask Marcel before
   restarting.**

## Lessons from real use (2026-12-10)

- **Sign-in.** Lidl sends the one-time code only to the app address
  `lidl-com.monsieur-cuisine.Companion://login/prod?code=…`.
  - There is no way around it: device code login is refused (`invalid_client`), and no
    other return address is accepted.
  - The two routes are the browser helper and pasting the address from the developer
    tools.
  - A phone or tablet cannot do it.
  - Never automate the password or the captcha.
- **Pair the Smart right after sign-in.** While unpaired, the Smart had Wi-Fi but the
  cloud reported `DISCONNECT`. After pairing it connected and live data arrived.
- **Standby.** The Smart goes to standby after 5–20 minutes and then reports nothing.
  Turning or pressing the knob wakes it.
- **External step URL.** The Home Assistant frontend opens only absolute `http(s)` URLs
  and silently drops a relative path.
- **iPhone.**
  - Clicking a `display:none` file input does nothing.
  - In the Home Assistant companion app, `capture="environment"` crashed the app (0.7.1).
    Since 0.7.2: no `capture` attribute, and no live scan in the app. Not yet verified
    on a device.
- **Opening a recipe on the Smart.** It only works for recipes saved as private, and a
  private recipe needs a cover: details at least 1560×945, thumbnail 780×473, both as
  base64 JPEG. Drafts are refused (`catalogue_unavailable`). Sending a large base64
  image through an MCP tool call is impractical.

## Open work, roughly in order

1. **Recipes on the Smart without a photo.** Generate a default cover inside the
   integration (a plain JPEG at the required size) when no `private_cover` is given. Then
   `send_recipe` + `open_recipe_on_smart` works in two calls. Marcel does not care about
   the picture.
2. **Pairing in the iOS companion app.** Verify that 0.7.2 no longer crashes and that the
   photo picker reads the QR code.
3. **Open quality-scale items** (see `quality_scale.yaml`): new or removed appliances
   without a reload, icon translations, stale devices, strict typing, config-flow coverage
   in the Home Assistant harness, and the protocol code as a PyPI library.
4. **English code and comments.** About half are still German.

## Rules

- No secrets in the repo: tokens, QR pairing JSON, IPs or account data.
- Delete decoded QR text after use.
- Diagnostics must stay redacted.
- Credit upstream (MrVain74 and the PR authors) in the README, CHANGELOG and LICENSE.
