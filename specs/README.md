# Specs

Every change belongs to one spec. Load one packet with `./scripts/spec-context H009`. Check the index with `./scripts/spec-context --check`. See [docs/SPEC-KIT.md](../docs/SPEC-KIT.md) and the [constitution](../.specify/memory/constitution.md).

See [ANALYSIS.md](ANALYSIS.md) for the latest cross-check. H001 to H010 were written after the fact from code, CHANGELOG and tests. Their task lists show which requirement has a named test and which gaps stay open.

| ID | Spec | Packet | Status |
|---|---|---|---|
| H001 | Lidl sign-in, account lifecycle and Smart pairing | [spec](H001-sign-in-and-pairing/spec.md) · [state](H001-sign-in-and-pairing/state.md) | Shipped |
| H002 | Live status and kitchen sensors | [spec](H002-live-status-and-kitchen-sensors/spec.md) · [state](H002-live-status-and-kitchen-sensors/state.md) | Shipped |
| H003 | Recipes: panel, editor, cover, import and Lidl export | [spec](H003-recipes-panel-editor-cover-import/spec.md) · [state](H003-recipes-panel-editor-cover-import/state.md) | Shipped |
| H004 | Recipe lists, favourites and weekly planner | [spec](H004-lists-favourites-planner/spec.md) · [state](H004-lists-favourites-planner/state.md) | Shipped |
| H005 | Shopping lists and Home Assistant to-do | [spec](H005-shopping-lists-and-todo/spec.md) · [state](H005-shopping-lists-and-todo/state.md) | Shipped |
| H006 | Cooking page, step details and machine steps | [spec](H006-cooking-page-and-machine-steps/spec.md) · [state](H006-cooking-page-and-machine-steps/state.md) | Shipped |
| H007 | Waking a sleeping Smart | [spec](H007-waking-the-smart/spec.md) · [state](H007-waking-the-smart/state.md) | Shipped |
| H008 | AI tools, cooking bot and skills | [spec](H008-ai-tools-bot-and-skills/spec.md) · [state](H008-ai-tools-bot-and-skills/state.md) | Shipped |
| H009 | Firebase sync, IHateCooking relay and device sharing | [spec](H009-firebase-relay/spec.md) · [state](H009-firebase-relay/state.md) | Shipped |
| H010 | Diagnostics, migration, setup and quality scale | [spec](H010-diagnostics-migration-quality/spec.md) · [state](H010-diagnostics-migration-quality/state.md) | Shipped |
| H011 | Sync endpoint allowlist: the connector token goes only to the known host | [spec](H011-sync-endpoint-allowlist/spec.md) · [state](H011-sync-endpoint-allowlist/state.md) | Released in 2.9.0 |
| H012 | Cover download guard: no private addresses, no blind redirects | [spec](H012-cover-download-guard/spec.md) · [state](H012-cover-download-guard/state.md) | Released in 2.9.0 |
| H013 | Relay job hardening: bounded input and a documented trust boundary | [spec](H013-relay-job-hardening/spec.md) · [state](H013-relay-job-hardening/state.md) | Released in 2.9.0 |
| H014 | Destructive tools ask for a confirmation in code | [spec](H014-destructive-tool-confirmation/spec.md) · [state](H014-destructive-tool-confirmation/state.md) | Released in 2.9.0 |
| H015 | Flow token lifetime, local secret files and housekeeping | [spec](H015-flow-tokens-local-files-housekeeping/spec.md) · [state](H015-flow-tokens-local-files-housekeeping/state.md) | Released in 2.9.0 |
| H016 | CI and dependency supply chain | [spec](H016-ci-supply-chain/spec.md) · [state](H016-ci-supply-chain/state.md) | Released in 2.9.0 |
| H017 | Documentation matches the current behaviour | [spec](H017-documentation-accuracy/spec.md) · [state](H017-documentation-accuracy/state.md) | Merged |
| H018 | Code notes, source strings and CI match the current state | [spec](H018-code-notes-and-ci-accuracy/spec.md) · [state](H018-code-notes-and-ci-accuracy/state.md) | Merged |
| H019 | The recipe panel is tested in a real Home Assistant | [spec](H019-panel-e2e-in-real-home-assistant/spec.md) · [state](H019-panel-e2e-in-real-home-assistant/state.md) | Merged |
| H020 | Shopping list works in the local kitchen | [spec](H020-local-shopping-list/spec.md) · [state](H020-local-shopping-list/state.md) | Merged |
| H023 | The integration stops switching and sharing house devices | [spec](H023-remove-device-switching-from-integration/spec.md) · [state](H023-remove-device-switching-from-integration/state.md) | Merged |
| H024 | Stateless Smart service: pair and open recipes without Home Assistant (stage 2, one household) | [spec](H024-stateless-smart-service/spec.md) · [state](H024-stateless-smart-service/state.md) | In progress |
| H025 | List actions check the caller, photos use the public AI Task call | [spec](H025-permissions-and-public-ai-task/spec.md) · [state](H025-permissions-and-public-ai-task/state.md) | Merged |
| H026 | Follow-up to the HACS review: same kinds of gaps elsewhere | [spec](H026-review-follow-up/spec.md) · [state](H026-review-follow-up/state.md) | Merged |
| H027 | Read every page of an IHateCooking sync | [spec](H027-read-every-sync-page/spec.md) · [state](H027-read-every-sync-page/state.md) | Planned for 2.11.1 |
| H028 | The sync with IHateCooking loses no change | [spec](H028-sync-loses-no-change/spec.md) · [state](H028-sync-loses-no-change/state.md) | Planned for 2.11.1 |
| H029 | Every screen is tested in a real Home Assistant | [spec](H029-every-screen-tested/spec.md) · [state](H029-every-screen-tested/state.md) | Planned for 2.11.1 |
| H030 | The account choice shows only Deutsch and English | [spec](H030-account-language-names/spec.md) · [state](H030-account-language-names/state.md) | Planned for 2.11.1 |
| H031 | One odd recipe, text or account no longer holds up the others | [spec](H031-open-sync-and-relay-faults/spec.md) · [state](H031-open-sync-and-relay-faults/state.md) | Planned for 2.11.1 |
| H032 | Setup and settings are tested by clicking and saving | [spec](H032-settings-saved-by-click/spec.md) · [state](H032-settings-saved-by-click/state.md) | Planned for 2.11.1 |

## Security review of v2.8.0 (2026-12-21): finding to spec

| Finding | Measure |
|---|---|
| 1 Firebase connector token rotation | Backend and Marcel (IHateCooking spec 027); not a change in this repository |
| 2 Foreign sync host | H011 |
| 3 Relay jobs and chat history | H013 (FR-05, real message roles, deliberately not built) |
| 4 Cover download redirects and private targets | H012 |
| 5 Destructive AI tools | H014 |
| 6, 7, 9 Flow tokens, local secret files, housekeeping | H015 |
| 8 CI and dependency supply chain | H016 |
| 10 INFO, verified good, keep | H015 FR-06: regression tests |
