# Spec 027 T006 real Home Assistant QA

Run from the Monsieur-Cuisine-HA repository root with the existing HA 2026.11.3 environment, its frontend, Playwright, and Chromium.

```sh
.havenv/bin/python tools/real_ha_playwright.py
```

The runner copies the candidate integration into temporary HA configuration, uses synthetic credentials, and binds both HA and the Firebase fixture to loopback. It drives config and options flows through the authenticated HA frontend API in Chromium. It also clicks through Devices & services and Configure into the Sync and relay forms. Form submissions and response-schema assertions use the authenticated frontend API. The fixture replaces Firebase, the conversation provider and Smart transport. HA executes its actual config flows, relay, permissions and recipe service.

## Sanitized evidence

Run in the CI job `relay-browser` (`.github/workflows/tests.yml`) and by hand in an environment that has Home Assistant 2026.11.3, its frontend, Playwright and Chromium in one virtual environment.

The IHateCooking board reports (spec 027, T006, written by the earlier DEV session) that the runner passed all 11 checks on an isolated instance with simulated Firebase, conversation provider and Smart transport: restart without a selection leaves the relay off, saving valid options starts polling without a restart, disabling stops it, permission checks and disconnect pass. An earlier sandboxed run stopped with `BLOCKED loopback bind on 127.0.0.1: [Errno 1] Operation not permitted`.

On 2026-12-21 this runner passed 11 of 11 checks locally, with Home Assistant 2026.10.4 and again with 2026.11.3. See the [tasks of H009](../specs/H009-firebase-relay/tasks.md).

## Recipe panel (H019)

```sh
.havenv/bin/python tools/panel_ha_playwright.py
```

This second runner signs in through the config flow and clicks through recipes, favourites, shopping list, planner and bot at phone size, in the same CI job. It takes about 15 seconds. The Lidl cloud is simulated by `tools/lidl_cloud_fixture.py`, which records every request outside the known contract; one such request fails the run. It cannot notice changes on the vendor's side. With `SCREENSHOT_DIR=…` it keeps a screenshot of a failure.

## Sync with IHateCooking (H028)

```sh
.havenv/bin/python tools/sync_ha_playwright.py
```

This runner connects a Local Kitchen to a simulated household and checks at phone size that no change gets lost: both sides change the same recipe, the app sends a tick late, a line changes while a sync runs, and the integration is set up again. It takes about 15 seconds. The household follows the rules of IHateCooking's backend, read from its code; it is not the backend itself. With `SCREENSHOT_DIR=…` it keeps a picture of every step.

## Every screen (H029)

```sh
SCREENSHOT_DIR=/tmp/screens .havenv/bin/python tools/screens_ha_playwright.py
```

This runner opens all 42 screens twice, in German at phone size and in English on a computer, and keeps a picture of each. It takes about a minute and a half. Look at the pictures after a change to the panels.

On the test instance it shows the 26 screens of a Local Kitchen and deletes its recipe again:

```sh
HA_TEST_URL=http://127.0.0.1:8124 HA_TEST_USERNAME=… HA_TEST_PASSWORD=… \
  SCREENSHOT_DIR=/tmp/screens python tools/screens_ha_playwright.py
```

It accepts only loopback addresses and stops if the account is not a Local Kitchen.

## Setup and settings (H032)

```sh
SCREENSHOT_DIR=/tmp/settings .havenv/bin/python tools/settings_ha_playwright.py
```

This runner uses only clicks and typing to add and delete accounts, connect the app, pair the Smart, sign in again and fill in every settings form. It also makes the usual mistakes and expects the matching message. After saving it opens each form again and compares the values; where a setting has an effect, it checks that too: the chosen shopping list, the bot's agent, the relay's answer, the sync that starts and stops. It goes round twice, in German at phone size and in English on a computer, which takes about two and a half minutes. The plugs come from Home Assistant's own `kitchen_sink` integration, the Lidl cloud and the household are simulated. Not covered: Lidl's own sign-in page, the browser helper and reading a QR code from a photo.
