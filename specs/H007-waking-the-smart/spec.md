# H007 Waking a sleeping Smart

Status: shipped; the spec was written after the fact. Linked: HACS spec 027.

## Scope

Module: `wake.py` and the wake step of the config flow. A sleeping Smart refuses CONNECT with code 80014. Switching its plug off for 20 s and on boots it; it is back on the cloud within two minutes (AGENTS.md, seen twice on 2026-12-11).

## User Scenarios & Testing

### 1. A sleeping Smart is woken without touching it (Priority: P1)

Given the Smart's plug is configured with a power meter, when a recipe is to be opened on the Smart (`open_recipe_on_smart` with `connect_if_needed`) and the Smart sleeps, then the plug is switched off for 20 s and on again, and the Smart is back on the cloud within about two minutes.

Independent test: `tests_ha/test_wake.py::test_sleeping_smart_is_power_cycled` (FR-01). Live: seen twice on 2026-12-11 (AGENTS.md).

### 2. The plug is left alone when it should be (Priority: P1)

Given the plug shows a draw above the threshold, or a programme is running, then the plug stays on. The threshold is an option, 3 W by default.

Independent test: `tests_ha/test_wake.py` (FR-02, FR-03).

### 3. Waking is set up deliberately (Priority: P3)

Given the options menu, when the user switches waking on, then saving is refused without a plug (`wake_no_switch`) and with a plug that has no power reading (`wake_no_power`). With waking off the plug is cleared. An unanswered wake step during sign-in ends with waking off.

Independent test: `tests_ha/test_wake.py::test_configure_offers_pairing_and_waking`, `tests/test_callback_flow.py` (FR-04, FR-05).

## Edge cases

- The cloud reports a sleeping Smart as connected for about 15 minutes and accepts CONNECT meanwhile, so only the plug reading decides (AGENTS.md, 1.9.1).
- A plug can report small changes late.

## Out of scope

Pairing (H001). The cloud keeps reporting a sleeping Smart as connected for about 15 minutes, so only the plug reading may decide.

## Requirements

- FR-01 A sleeping Smart is power-cycled through its plug.
- FR-02 The plug stays on unless its reading shows a sleeping Smart, and during a programme.
- FR-03 The wake threshold is an option (default 3 W).
- FR-04 Waking needs plug control. Configure offers pairing and waking.
- FR-05 A wake step that is not answered ends with waking off.

## Success criteria

- SC-01 Power-cycle decisions follow the plug reading in the harness (FR-01 to FR-03).
- SC-02 The real power cycle on Marcel's plug was seen twice live (AGENTS.md) and is not re-run by tests.
