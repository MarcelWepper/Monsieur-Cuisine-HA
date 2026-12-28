# H026 Follow-up to the HACS review: same kinds of gaps elsewhere

Status: merged (pull request 25, 2026-12-28). Linked: H025 (review of 2026-12-28), H008 (AI tools), H010 (diagnostics), H023 (device switching removed).

## Scope

A check of `main` (002a125) against both HACS reviews found every requested change in place. Marcel asked on 2026-12-28 to apply the same points to the whole integration. This spec covers what that search found: permission checks, redaction, Home Assistant interfaces, dead code and the README.

## User Scenarios & Testing

### 1. An agent reveals no cooking status to a user without access (Priority: P1)

Given a user who may not read the Smart's status, when an agent acting for them asks for the cooking status, then it is refused.

### 2. The documentation says what the connection does (Priority: P1)

Given the README section on IHateCooking, when a user reads it, then it does not promise device sharing or switching, which H023 removed.

## Edge cases

- Agents running without a user (automations) keep the cooking status.
- A preferred AI Task entity that cannot read pictures leads to an error. Another entity, possibly another provider, is not used silently.

## Out of scope

- `TokenAuth` (used by `tools/mc_cli.py`) and `KitchenStore.record_cook` (kept by H018) stay.
- The relay reports the cooking status of every loaded account, not only of its own. This is existing behaviour that the administrator turns on with the relay.

## Requirements

- FR-01 The tool `get_cooking_status` needs read access to the kitchen status entity and refuses unknown or inactive users.
- FR-02 Photo functions leave the choice of the preferred AI Task entity to Home Assistant and read no AI Task data from `hass.data`. When Home Assistant reports none or a removed one, the first entity that can read pictures is named.
- FR-03 Diagnostics redact the household's cooking preferences (`ai_instructions`), device lists stored before H023 and the serving size ID, which identifies a recipe.
- FR-04 The README describes no device sharing or switching, names the panel as the sidebar does, lists the recipe list actions and says which permissions the actions check.
- FR-05 An agent gets the household's skills, cooking preferences and shopping list name only for a user who may read the account.
- FR-06 `copy_shopping_list` needs read access to the source list, like the panel, and refuses inactive users.
- FR-07 The unused `SyncAdapter`, `SYNC_MODES`, `TOOLS` and unused imports are gone.

## Success criteria

- SC-01 Tests for FR-01, FR-03, FR-05 and FR-06 fail without the change and pass with it.
- SC-02 The entity choice is tested on Home Assistant 2026.11.3, the version whose error keys it uses.
