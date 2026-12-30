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
- `tools/panel_ha_playwright.py`: clicks through the recipe panel in a real Home Assistant.
  `tools/lidl_cloud_fixture.py` is its strict cloud: a new or changed request needs its route there.
- `tools/sync_ha_playwright.py`: the sync with a simulated IHateCooking household, through the panel.
- `tools/screens_ha_playwright.py`: opens every screen and takes a picture of it. A new screen belongs on its list.
- `tools/settings_ha_playwright.py`: fills in setup and every settings form by clicks, saves, opens them again and checks the values. A new field belongs there.
- `browser-helper/`: optional Chrome extension for sign-in.

## Test

```bash
python3 -m venv .venv && .venv/bin/pip install -r requirements_test.txt grpcio
.venv/bin/python -m pytest tests -q
uv venv -p 3.14 .havenv && uv pip install -p .havenv/bin/python pytest-homeassistant-custom-component grpcio cryptography pyyaml jinja2 hassil home-assistant-intents gazetteer-matcher PyTurboJPEG
.havenv/bin/python -m pytest tests_ha -q -o asyncio_mode=auto
.havenv/bin/python tests/ha_runtime_smoke.py
tools/browser_tests.sh
```

- Run the **full test suite** (unit, HA, smoke, and Playwright browser tests including `tests/full_ui_browser.cjs` across Chromium + WebKit when installed) before pushing and at every `Z` or `X` version bump. `full_ui_browser.cjs` checks all 5 tabs end-to-end, mobile `390×844` layout/overflow bugs, and zero console/page errors.
- **Protect the Cooking Bot (`Koch`):** Never ship changes to `chat.py`, `llm_api.py`, `pantry_index.py`, `skills.py`, or the Bot tab in `www/recipes.js` without verifying:
  1. Normal text chat, photo chat (including `ai_task` auto-fallback when no preferred entity is set in HA General settings), LLM tools, and skills loading in `tests_ha/`.
  2. Mobile 390px layout (`noOverlap` between `#chatLog` and `#chatForm`, visible Agent picker, photo upload + 1-tap quick chips) in `tests/chat_tab_browser.cjs`.
  3. Live HA compatibility of `conversation.koch` and `ai_task.google_ai_task` before releasing, and **never** restart HA while `sensor.monsieur_cuisine_cooking_state` / `kitchen_status` shows active cooking.
- Some stubbed tests (`tests/test_redeem_once.py`, `tests/test_reauth.py`) load
  `config_flow.py` by rewriting its relative imports by hand. A new module imported
  from `config_flow.py` must also be stubbed or loaded there.

## Versioning & Release (`Z.X.Y`)

- **`Y` (patch):** bugfixes only.
- **`X` (minor):** new features.
- **`Z` (major):** only bumped when Marcel explicitly says so.

1. Run the full test suite above (mandatory before every push / `Z` or `X` bump).
2. Bump `version` in `manifest.json` and add a `CHANGELOG.md` entry at the top.
3. Merge `dev` into `main` through a pull request (see *Branches and pull requests*).
   Wait for the Tests, hassfest and HACS checks to pass on `main`.
4. Tag `vZ.X.Y` and push the tag. The Release workflow checks that the tag matches the
   manifest and uses the CHANGELOG section as release notes.
5. Install on Marcel's Home Assistant: Marketplace (HACS) repository id `1491353449`,
   first `update_information`, then `download` with the version.
6. The new version only loads after a Home Assistant restart. **Ask Marcel before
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
  `send_recipe` with `private: true` (and no `private_cover`) auto-generates a plain dark cover
  (`#223843`, no title since 1.14.0) at 1560×945 and 780×473, so
  `send_recipe(private=true)` + `open_recipe_on_smart` works in two calls.
- **Recipe lists and favourites.** The plain bookmark routes are refused on `mc-api.tecpal.com`;
  the companion app's **encrypted** routes work (`_request_encrypted`, see
  `docs/WEB-API-BOOKMARKS.md`). Verified live on 2026-12-10: list, create, rename, delete, list
  contents, add, remove, favourites (list 0), and `bookmark_memberships()` (favourites appear as
  `listId 0`). Removing from the favourites uses `forceDelete`, which empties **every** list; since
  1.3.1 `remove_recipes_from_list` re-adds the recipe's other lists right after.
- **Sidebar panel (`www/recipes.js`, `recipe_panel.py`).** Tabs: Recipes, Favourites, Shopping,
  Planner, Bot. The Favourites tab has list tiles (cover collage from `coverPhoto`), recipe cards, and
  one chip per list (`role=checkbox`, `aria-checked`; never `aria-pressed`, which marks the search
  result rows). Own recipes get **Change photo** (panel command `cover`: read the own recipe,
  `recipe_from_api` → `build_payload`, upload both sizes, `update_recipe`).
- **Change photo** works (confirmed by Marcel on the phone). 1.5.1 refuses recipes that a rewrite
  would simplify (`rewrite_would_lose`).
- **Smart screen.** Only `private-publish` recipes show under "Meine Rezepte", never drafts.
- **Smart step screen (1.14.0, from Marcel's report on 2026-12-11).** A programme step shows only
  its settings, not its text, and the cover lies behind the step text. So amounts go into their own
  text step before the programme (as Lidl's recipes do), and generated covers carry no title.
- **Recipe editor (1.7.0, `recipe_edit.py`).** Panel commands `recipe_get` / `recipe_save`;
  round trip verified live on 2026-12-11.
- **Recipe wizard (1.8.0).** Mirrors the website's four steps. `recipe_create` stores a draft
  first, then adds picture and private status; a later failure is returned as `complete: false`
  so that nothing is created twice. Other automatic programmes than manual, scale and roast are
  not offered because their stored format is unknown.
- **Waking the Smart (1.9.0, `wake.py`).** A sleeping Smart refuses CONNECT with code 80014;
  switching its plug off for 20 s and on boots it, and it is back on the cloud within 2 minutes
  (seen twice on 2026-12-11). Asleep it draws under 1 W, awake about 6 W. The cloud keeps
  reporting a sleeping Smart as connected for about 15 minutes and accepts CONNECT meanwhile,
  so only the plug reading may decide (1.9.1). Marcel's plug can report small changes late.
- **Shopping list, adding recipes (1.13.2, verified live 2026-12-11).** `POST
  api/v1/users/shoppingList/recipes` with **one** object `{recipeId, servingSizeId}` per request,
  the serving size id as text. The website's `api/v2/...` array is not routed on `mc-api`.
  **Own recipes are refused** ("Recipe serving size not found"); the website has no button for
  them either. Free items go to `api/v1/users/shoppingList/customItems` (`{name, amount}`);
  add, tick and delete verified live on 2026-12-21.
- **Ingredient names.** Catalogue recipes name their ingredients only for requests with
  `device-type: web`; the rows are in `servingSizes[].ingredients`, `ingredientGroups` holds
  headings.
- **Actions for agents (1.14.0, `recipe_services.py`).** Each action builds a panel message and runs
  `recipe_panel.run_command` with a stand-in connection, so panel and actions share one code path.
  Calls without a user (automations) count as admin, like the integration's other actions.
- **Cooking page (1.17.0, `cooking_panel.py`, `www/cooking.js`).** `async_track_state_change_event` on the
  kitchen status sensors registers the panel `mc-cooking` (sidebar "Kochen") while a state in `COOKING`
  holds and removes it afterwards (`frontend.async_remove_panel` fires `panels_updated`, so the sidebar
  follows). The sensor attribute `ingredients` comes from `ingredients_of(portionsgroesse_waehlen(...))`.
- **AI tools (1.15.0, `llm_api.py`).** An `llm.API` per account (`monsieur_cuisine_cloud-<entry_id>`),
  registered while the option `ai_tools` is on (default). Each tool calls one of the integration's
  actions with `llm_context.context`. Tool schemas use `probatio`.
  `repair_recipe` is deliberately not a tool: it replaces the recipe's photo. Gemini turns
  free-form object parameters into a `json` string field, so `save_recipe` takes `recipe_json` (text).
  Cooking bot tab (`chat.py`, panel actions `chats`, `chat_get`, `chat_send`, `chat_rename`,
  `chat_delete`): store `monsieur_cuisine_cloud.chats` keyed by user id; `chat._converse` wraps
  `conversation.async_converse` (patch it in tests: the HA harness has no `hassil`). A chat older than
  4 minutes is sent with `extra_system_prompt` holding its last 20 messages.
- **Weekly planner writes (1.15.0, add, move and remove verified live on `mc-api` on 2026-12-21).** Website JS routes:
  `POST api/v1/users/weeklyPlanner` with `{"recipeId": int, "plannedTime": "YYYY-MM-DD 00:00:00"}`;
  move via `PATCH api/v1/users/weeklyPlanner` with `[{"id": entry_id, "plannedTime": "YYYY-MM-DD 00:00:00", "status": true}]`;
  remove via the same `PATCH` with `[{"id": entry_id, "status": false}]`. `id` is the planner entry
  id (`row["id"]`), not the recipe id. Days outside `[today - 7d, today + 400d]` are rejected.
  Panel actions `planner_add`/`planner_move`/`planner_remove`, HA actions `add_to_weekly_planner`/
  `move_in_weekly_planner`/`remove_from_weekly_planner`, and LLM tools `add_to_planner`/
  `move_planned`/`remove_planned` (in the `shopping` tier).
- **Recipe cover action (1.15.0, `cover_image.py`, `set_recipe_cover`).** Admin-only action that
  reads `image_path` (checked via `hass.config.is_allowed_path`, max 15 MB) or downloads `image_url`
  (public http/https only, no private targets or blind redirects since H012, 20 s timeout, max 15 MB), centre-crops and resizes via Pillow to
  1560×945 and 780×473 (quality 88 down to 60 if > 2.8M base64 chars), and delegates to the panel's
  `cover` action (keeping `recipe_id` and list memberships).
  Options (all under **Configure**): `ai_tools`, `ai_access` (read | shopping | full, tool sets in
  `llm_api._LEVELS`), `ai_instructions` (appended to the API prompt), `shopping_list` (default
  to-do list for `local`), `list_style` (auto | products | lines), `skip_staples` (uses
  `account.aisle` == "staples"), `asleep_watts` (wake threshold, 3 W default).
- **Bring! lists (1.14.1).** `COMPACT_LISTS` in `recipe_panel.py`: for these platforms `plan_compact`
  writes plain names and amounts and keeps the count in the store `monsieur_cuisine_cloud.shopping_ledger`.
  `bring_name` maps to Bring!'s article names (`mcbridge/bring_articles_de.json`, from
  web.getbring.com/locale/articles.de-DE.json); only those land in a section. Aliases in `_BRING_ALIAS`.
- **Escaped text.** The cloud returns typed text HTML-escaped (`&` → `&amp;`); decode it with
  `payload.plain()` wherever it is read.
- **Panel updates.** An open Home Assistant app keeps the old panel code; close it fully.

## Open work, roughly in order

1. **HACS default store.** Application PR https://github.com/hacs/default/pull/16144 is open
   (opened 2026-12-10, approved by Marcel). The failing "Require Pull Request labels" check is
   normal until a HACS maintainer labels it. Answer reviewer questions; don't request reviews.
2. **Nicer generated covers** (offered to Marcel, not yet decided). Leave own photos untouched.
3. **Open quality-scale items** (see `quality_scale.yaml`): only `dependency-transparency` is
   still `todo` (the protocol code as a PyPI library). Appliances without a reload, icon
   translations, stale devices, strict typing and config-flow coverage in the HA harness are done.
4. **English code and comments.** Test names are English (2026-12-21). Comments and some
   strings in the code are still German in part.
5. Browser tests (`tests/recipe_panel_browser.cjs`, `tests/kitchen_card_browser.cjs`) run in CI and
   locally with `tools/browser_tests.sh`: Python's Playwright package brings its own Node, so the Mac
   needs no Node install. The first run sets up `.pwvenv` and downloads Chromium (about 500 MB in
   `~/Library/Caches/ms-playwright`). `SCREENSHOT_DIR=… tools/browser_tests.sh` keeps screenshots.

## Rules

- No secrets in the repo: tokens, QR pairing JSON, IPs or account data.
- Delete decoded QR text after use.
- Diagnostics must stay redacted.
- Credit upstream (MrVain74 and the PR authors) in the README, CHANGELOG and LICENSE.

## Spec-driven work

Every change belongs to one spec in `specs/` (IDs `H001`, `H002`, …). Follow `docs/SPEC-KIT.md` and `.specify/memory/constitution.md`. Run `./scripts/spec-context --check` before a pull request. Requirements of the IHateCooking app belong to the IHateCooking repository.

## Branches and pull requests

There are two branches: `dev` for all work and `main` for releases (Marcel, 2026-12-30).
Commit to `dev`, one spec per commit where possible, and name the spec in the commit.
The full test suite passes before every push. Do not open other branches.
For a release, open a pull request from `dev` to `main` with the specs, test evidence,
open points and any related IHateCooking pull request. Marcel merges it after the required
checks pass. Keep `dev`, and merge `main` back into it right after a squash merge, so that
the two branches do not drift apart.
Public PR workflows use hosted runners. Production E2E runs only from
IHateCooking's protected environment on its private runner.
