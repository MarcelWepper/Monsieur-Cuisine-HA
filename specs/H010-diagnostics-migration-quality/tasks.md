# H010 tasks

Mapping is by test name. [x] means a test with a matching name exists and its body was not yet read in full. [ ] means no test shown.

- [x] FR-01 `tests_ha/test_init.py::test_setup_and_unload`
- [x] FR-02 `tests_ha/test_init.py::test_action_without_loaded_account_raises_translated_error`
- [x] FR-03 `tests_ha/test_init.py::test_diagnostics_are_redacted` (checks four secret values are absent and the device reduction; it does not check each field of `TO_REDACT` or the live fields)
- [x] FR-04 `tests/test_migration.py`
- [x] FR-05 new `tests/test_quality_scale.py` (2026-12-21, passes): 52 rules, 48 done, 3 exempt, 1 todo.
- [x] FR-06 `mypy` run (54 files, no issues).

## Test bodies read

2026-12-21, assertions read: `tests/test_migration.py` (token renamed, sign-in kept, a new value is not overwritten, input not mutated, version equals the config flow's), `tests_ha/test_init.py` (setup reaches LOADED with entities and starts the live stream; action without account raises `account_not_loaded`).

## Open gaps

- [x] AGENTS.md open work item 3 was corrected on 2026-12-21: only `dependency-transparency` is `todo`, the rest is done as `quality_scale.yaml` and `tests/test_quality_scale.py` say.
- [x] The 95 % coverage gate, hassfest and HACS passed in CI on pull request 3 (2026-12-21): jobs `pytest-homeassistant (95 % coverage)`, `hassfest`, `hacs`, `specs`, `recipe-panel` and `HA relay browser acceptance` all green after pinning `habluetooth==7.3.0`.
- [x] `tests/ha_runtime_smoke.py` ran on 2026-12-21: 16 tests, OK.
- [x] `tests/full_ui_browser.cjs` added to the CI job `recipe-panel` on 2026-12-21 (Chromium only on the runner; the test skips WebKit when it is not installed). It passed on pull request 3 (H008).
- [x] `tools/real_ha_playwright.py` passed 11 of 11 checks locally on 2026-12-21 (after installing `playwright==1.58.0`, `av==19.0.2` into `.havenv` with Marcel's yes). It also runs in the CI job `relay-browser`.

## Files

- tests_ha/test_init.py
- tests/test_quality_scale.py
- .github/workflows/tests.yml
- tests/test_migration.py
- mypy.ini
- custom_components/monsieur_cuisine_cloud/diagnostics.py
- custom_components/monsieur_cuisine_cloud/migration.py
- custom_components/monsieur_cuisine_cloud/quality_scale.yaml
- custom_components/monsieur_cuisine_cloud/manifest.json
- .github/ISSUE_TEMPLATE/bug_report.yml
