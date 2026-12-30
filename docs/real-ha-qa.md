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
