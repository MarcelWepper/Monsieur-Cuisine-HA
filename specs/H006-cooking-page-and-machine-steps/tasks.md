# H006 tasks

Mapping is by test name. [x] means a test with a matching name exists and its body was not yet read in full. [ ] means no test shown.

- [x] FR-01 `tests_ha/test_cooking_panel.py::test_the_page_follows_the_cooking_state`
- [x] FR-02 `tests_ha/test_cooking_details.py`
- [x] FR-03 `tests/test_steps.py`
- [x] FR-04 `tests_ha/test_machine_steps_export.py`

## Test bodies read

2026-12-21, assertions read: `tests_ha/test_cooking_panel.py` (registers `mc-cooking` with `/cooking.js`, removes it afterwards), `tests_ha/test_cooking_details.py` (`None` when idle, `{"state": "running"}` when fields are unknown; the full detail dict comes from the uncommitted working tree), `tests_ha/test_machine_steps_export.py` (device settings, reverse as counter-clockwise, step without a machine setting has no `mode`, round trip), `tests/test_steps.py` (reported size wins, 1-based index, empty info without a recipe).

## Open gaps

- [x] `cooking_panel.py` and `tests_ha/test_cooking_details.py` carry uncommitted changes by another contributor. This is a constraint, not a gap: leave them alone until committed (see the constraints above). The mapping was run against that working tree.
- [x] IHateCooking spec 031 (guided cooking) is out of scope here (Marcel, 2026-12-21: the IHC app is not part of this work).
- [x] `tests/cooking_page_browser.cjs` passed locally on 2026-12-21 (de and en) and runs in the CI job `recipe-panel`. It was run against the working tree that includes the other contributor's uncommitted `cooking_panel.py`.

## Files

- tests_ha/test_cooking_panel.py
- tests_ha/test_cooking_details.py
- tests_ha/test_machine_steps_export.py
- tests/test_steps.py
- tests/cooking_page_browser.cjs
- custom_components/monsieur_cuisine_cloud/cooking_panel.py
- custom_components/monsieur_cuisine_cloud/sensor.py
