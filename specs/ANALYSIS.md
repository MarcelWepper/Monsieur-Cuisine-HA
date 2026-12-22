# Spec analysis, 2026-12-21

Read-only cross-check of H001 to H010 (the checks of `/speckit-analyze`, run by `scripts/spec-context --check` and by reading), and a comparison of code against spec (`/speckit-converge`). The Spec Kit skills themselves were not invoked in this session. The table and findings were brought up to date the same day after pull requests 9, 10 and 13; H011 to H016 were added by reading their `tasks.md`.

## What the check proves

- Every spec has spec, plan, tasks and state, user scenarios, and at least one `FR-NN` and `SC-NN`.
- Every `FR-NN` appears in `tasks.md`.
- Every test, file and test name that `tasks.md` cites exists, and each cited test contains an assertion.
- The constitution has no placeholders.

## What it does not prove

- That a test covers its requirement. Assertions were read for the tests listed under "Test bodies read" in each `tasks.md`. The rest is mapped by name.
- Behaviour on a real Smart, on the cloud or on Marcel's Home Assistant. Those are recorded in `AGENTS.md` as live observations.

## Status per spec

| Spec | FR | Without a test of their own | Open gaps |
|---|---|---|---|
| H001 | 9 | - | 0 |
| H002 | 7 | - | 0 |
| H003 | 9 | - | 0 |
| H004 | 7 | - | 0 |
| H005 | 6 | - | 0 |
| H006 | 4 | - | 0 |
| H007 | 5 | - | 0 |
| H008 | 7 | - | 0 |
| H009 | 16 | - | 1 |
| H010 | 6 | FR-06 (mypy run in CI) | 0 |
| H011 | 5 | FR-05 (decision) | 0 |
| H012 | 5 | FR-04 (wording in H003) | 0 |
| H013 | 5 | FR-04 (texts), FR-05 (deliberately not built) | 1 |
| H014 | 5 | FR-05 (decision) | 0 |
| H015 | 6 | - | 0 |
| H016 | 4 | - | 0 |

## Findings

- Every requirement of H001 to H010 has a named test or check. The process rule "never restart Home Assistant while cooking" is a constraint in H006 and constitution III, enforced by review.
- New tests on 2026-12-21: relay account and agent eligibility and timing, failed sync keeps data, state token length, plug pause, chat history cap, sync timeout, quality scale file.
- hassfest, HACS and coverage are CI results, not tests (H010 SC-02).
- Spec Kit's `check-prerequisites.sh` accepts H001 to H010 when `SPECIFY_FEATURE_DIRECTORY` points to the folder.
- Open gaps: rotation of the exposed connector token (H009, outside this repository) and real message roles in the chat history (H013 FR-05, open for Marcel).
- H009: server-side idempotency, clock skew, paging and concurrent writers are owned by the IHateCooking backend.
- `tools/real_ha_playwright.py` passed 11 of 11 locally on 2026-12-21 with simulated services (H009 SC-02).
- The constitution was ratified on 2026-12-21.
