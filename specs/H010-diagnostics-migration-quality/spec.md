# H010 Diagnostics, migration, setup and quality scale

Status: draft, written after the fact. Linked: HACS spec 027, spec 032-spec-ci.

## Scope

Module: `diagnostics.py`, `migration.py`, `__init__.py` setup and unload, `runtime.py`, `quality_scale.yaml`, `manifest.json`, `hacs.json`, CI workflows. Setup, unload, entry migration, redacted diagnostics and Home Assistant quality-scale status.

## User Scenarios & Testing

### 1. A user attaches diagnostics to an issue (Priority: P1)

Given an entry, when the user downloads diagnostics, then no token, user id, companion id or Smart id appears, devices are reduced to model and connection fields, and live recipe fields are redacted.

Independent test: `tests_ha/test_init.py::test_diagnostics_are_redacted` (FR-03).

### 2. An old installation is updated (Priority: P1)

Given an entry from version 1, when Home Assistant migrates it, then the Lidl token is renamed, the sign-in is kept, an existing new field is not overwritten and the input is not mutated.

Independent test: `tests/test_migration.py` (FR-04).

### 3. Maintainers ship a release (Priority: P1)

Given a change, when CI runs, then unit tests, tests_ha with 95 % coverage, strict typing, hassfest and HACS checks pass before a release is proposed.

Independent test: `.github/workflows/tests.yml`, `hassfest.yml`, `hacs.yml` (FR-06).

## Edge cases

- Actions are registered once in `async_setup` and raise a translated error while no account is loaded (FR-02).
- `quality_scale.yaml`: 48 rules done, 3 exempt, 1 todo (`dependency-transparency`) on 2026-12-21. AGENTS.md lists more open items than the file shows (FR-05).

## Out of scope

Feature behaviour (H001 to H009).

## Requirements

- FR-01 Setup and unload of an entry succeed.
- FR-02 Actions are registered once in `async_setup` and raise a translated error while no account is loaded.
- FR-03 Diagnostics redact the fields in `TO_REDACT` of `diagnostics.py` for data and options, and the live fields `recipe_id`, `recipe_name`, `recipe_image`. Devices are reduced to model and connection fields. No token, user id, companion id or Smart id appears.
- FR-04 Entry migration renames the Lidl token, keeps the sign-in, does not overwrite a new name and does not mutate its input. Its version matches the config flow.
- FR-05 `quality_scale.yaml` states a valid status (`done`, `todo`, `exempt`) for each of its 52 rules, explains every rule that is not `done`, and lists exactly one open rule: `dependency-transparency` (the protocol code is bundled, not on PyPI).
- FR-06 Strict typing passes on the integration.

## Success criteria

- SC-01 Unit, `tests_ha` and mypy pass on the frozen tree before a release is proposed (constitution II).
- SC-02 hassfest and HACS checks pass on the pull request (`.github/workflows/hassfest.yml`, `hacs.yml`; results per run, not a test).
