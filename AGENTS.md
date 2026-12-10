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
  - Clicking a `display:none` or `pointer-events:none` file input inside Shadow DOM is
    unreliable on iOS. Since `0.8.1`, the native `<input type="file">` overlays the
    "Scan a photo" button directly, and expired `flow_id` URLs auto-recover.
  - In the Home Assistant companion app, `capture="environment"` crashed the app (0.7.1);
    live scan is hidden in the app.
  - The Smart's QR code is dark red on a grey-white LCD with moiré. Since `0.8.2`,
    `pairing.js` extracts `min(G, B)` + contrast stretch, 3×3 box blur, and multi-scale
    full-frame decoding. **Verified live on iPhone 2026-12-10 (`ha-monsieur-cuisine` paired).**
- **Opening a recipe on the Smart.** Works for private recipes. Since `0.8.0`/`0.8.1`,
  `send_recipe` with `private: true` (and no `private_cover`) auto-generates a dark cover
  (`#223843`) with centred white recipe title text at 1560×945 and 780×473, so
  `send_recipe(private=true)` + `open_recipe_on_smart` works in two calls.
- **Custom recipe lists (`v0.9.0`).** Seven services are registered (`list_recipe_lists`,
  `create_recipe_list`, `rename_recipe_list`, `delete_recipe_list`, `list_recipes_in_list`,
  `add_recipes_to_list`, `remove_recipes_from_list`). Live-tested 2026-12-10 against
  `mc-api.tecpal.com`: `list`, `create`, `delete` work; `rename` returned HTTP 404 and
  `list_recipes_in_list` returned HTTP 422 (code 10005).

## Open work, roughly in order

1. **Refine `rename_recipe_list` (HTTP 404) and `list_recipes_in_list` (HTTP 422)** against
   `mc-api.tecpal.com`, and live-verify `add_recipes_to_list` / `remove_recipes_from_list`
   for both catalogue and own private recipes.
2. **Open quality-scale items** (see `quality_scale.yaml`): new or removed appliances
   without a reload, icon translations, stale devices, strict typing, config-flow coverage
   in the Home Assistant harness, and the protocol code as a PyPI library.
3. **English code and comments.** About half are still German.

## Rules

- No secrets in the repo: tokens, QR pairing JSON, IPs or account data.
- Delete decoded QR text after use.
- Diagnostics must stay redacted.
- Credit upstream (MrVain74 and the PR authors) in the README, CHANGELOG and LICENSE.
