# H006 Cooking page, step details and machine steps

Status: shipped; the spec was written after the fact. Linked: IHateCooking spec 031-language and guided cooking (HA part); spec 012-live-activity.

## Scope

Module: `cooking_panel.py`, `www/cooking.js`, the sensor `ingredients` and step details, `mcbridge/` step code and the machine-step export to the account payload. While a Smart cooks, the sidebar shows a cooking page; machine steps travel into the recipe payload.

## User Scenarios & Testing

### 1. The cooking page appears while the Smart cooks (Priority: P1)

Given the kitchen status sensors, when a state in `COOKING` holds, then the sidebar shows "Kochen" with ingredients and the running step. When the state ends, the entry disappears.

Independent test: `tests_ha/test_cooking_panel.py`, `tests/cooking_page_browser.cjs` (FR-01).

### 2. See what the machine does now and next (Priority: P1)

Given a running recipe, when the Smart reports a step, then the sensor shows details of the running step, device name, mode and next step, and leaves out unknown fields.

Independent test: `tests_ha/test_cooking_details.py`, `tests/test_steps.py` (FR-02, FR-03).

### 3. Machine steps travel with the recipe (Priority: P2)

Given a recipe with machine steps, when it is exported, then the steps reach the account payload and an app recipe's steps survive the round trip.

Independent test: `tests_ha/test_machine_steps_export.py` (FR-04).

## Edge cases

- On the Smart's step screen a programme step shows only its settings, so amounts go into a text step before the programme (AGENTS.md, 1.14.0).
- Never restart Home Assistant while cooking (constitution III).

## Out of scope

The live decoder (H002), the Smart step screen itself (AGENTS.md: a programme step shows only its settings).

## Requirements

- FR-01 The cooking page is registered in the sidebar while a state in `COOKING` holds and removed afterwards.
- FR-02 The kitchen sensors show details of the running step, device name, mode and next step, and leave out fields that are unknown.
- FR-03 The reported portion size wins over the default. The step index is 1-based. Step text comes from the description, falls back to the name and is flattened. Without a recipe the info is empty.
- FR-04 Machine steps reach the account payload. A recipe without a machine step still exports. App machine steps round-trip through the cloud mapping.

## Constraints (process, not code)

- Home Assistant is never restarted while a state shows active cooking (constitution III, AGENTS.md). Review enforces it before any restart.

## Success criteria

- SC-01 Cooking-page registration follows the state in the Home Assistant harness (FR-01).
- SC-02 `tests/cooking_page_browser.cjs` checks the page in a browser (passed locally on 2026-12-21, runs in the CI job `recipe-panel`).
