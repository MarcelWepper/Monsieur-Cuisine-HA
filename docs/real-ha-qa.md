# Spec 027 T006 real Home Assistant QA

Run from the Monsieur-Cuisine-HA repository root with the existing HA 2026.10.4 environment, its frontend, Playwright, and Chromium.

```sh
.pwvenv/bin/python tools/real_ha_playwright.py
```

The runner copies the candidate integration into temporary HA configuration, uses synthetic credentials, and binds both HA and the Firebase fixture to loopback. It drives config and options flows through the authenticated HA frontend API in Chromium. It also clicks through Devices & services and Configure into the Sync and relay forms. Form submissions and response-schema assertions use the authenticated frontend API. The fixture replaces Firebase, the conversation provider and Smart transport. HA executes its actual config flows, relay, permissions and recipe service.

## Sanitized evidence

Run in the CI job `relay-browser` (`.github/workflows/tests.yml`) and by hand in an environment that has Home Assistant 2026.10.4, its frontend, Playwright and Chromium in one virtual environment.

The IHateCooking board reports (spec 027, T006, written by the earlier DEV session, not rerun here) that the runner passed all 11 checks on an isolated instance with simulated Firebase, conversation provider and Smart transport: restart without a selection leaves the relay off, saving valid options starts polling without a restart, disabling stops it, permission checks and disconnect pass. An earlier sandboxed run stopped with `BLOCKED loopback bind on 127.0.0.1: [Errno 1] Operation not permitted`.

On 2026-12-21 this runner was not run locally. See [specs/H009-firebase-relay](../specs/H009-firebase-relay/spec.md).
