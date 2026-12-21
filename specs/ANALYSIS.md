# Spec analysis, 2026-12-21

Read-only cross-check of the ten drafts (the checks of `/speckit-analyze`, run by `scripts/spec-context --check` and by reading), and a comparison of code against spec (`/speckit-converge`). The Spec Kit skills themselves were not invoked in this session.

## What the check proves

- Every spec has spec, plan, tasks and state, user scenarios, and at least one `FR-NN` and `SC-NN`.
- Every `FR-NN` appears in `tasks.md`.
- Every test, file and test name that `tasks.md` cites exists, and each cited test contains an assertion.
- The constitution has no placeholders.

## What it does not prove

- That a test covers its requirement. Assertions were read for the tests listed under "Test bodies read" in each `tasks.md`. The rest is mapped by name.
- Behaviour on a real Smart, on the cloud or on Marcel's Home Assistant. Those are recorded in `AGENTS.md` as live observations.

## Status per spec

| Spec | FR with a test | FR open | Open gaps |
|---|---|---|---|
| H001 | 9 | - | 0 |
| H002 | 7 | - | 0 |
| H003 | 9 | - | 0 |
| H004 | 7 | - | 0 |
| H005 | 5 | - | 1 |
| H006 | 4 | - | 0 |
| H007 | 5 | - | 0 |
| H008 | 7 | - | 0 |
| H009 | 14 | - | 1 |
| H010 | 6 | - | 0 |

## Findings

- Every requirement now has a named test. The process rule "never restart Home Assistant while cooking" is a constraint in H006 and constitution III, enforced by review.
- New tests on 2026-12-21: relay account and agent eligibility and timing, failed sync keeps data, state token length, plug pause, chat history cap, sync timeout, quality scale file.
- hassfest, HACS and coverage are CI results, not tests (H010 SC-02).
- Spec Kit's `check-prerequisites.sh` accepts all ten specs when `SPECIFY_FEATURE_DIRECTORY` points to the folder.
- `AGENTS.md` still lists quality-scale items as open that `quality_scale.yaml` marks done.
- H009: server-side idempotency, clock skew, paging and concurrent writers are owned by the IHateCooking backend.
- `tools/real_ha_playwright.py` passed 11 of 11 locally on 2026-12-21 with simulated services (H009 SC-02).
- The constitution is a draft until Marcel ratifies it.
