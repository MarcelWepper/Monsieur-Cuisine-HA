# H005 tasks

Mapping is by test name. [x] means a test with a matching name exists and its body was not yet read in full. [ ] means no test shown.

- [x] FR-01 `tests/test_local_list.py`
- [x] FR-02 `tests/test_shopping_copy.py`
- [x] FR-03 `tests/test_local_list.py::test_compact_plan_*`, `test_bring_names_put_ingredients_into_supermarket_sections`
- [x] FR-04 `tests/test_account.py`
- [x] FR-05 `tests_ha/test_cov_init_coord_entities.py::test_coordinator_live_sensors_todo_calendar_and_wake` (the to-do entity is updated and deleted, unknown uid and renamed item are refused).

## Test bodies read

2026-12-21, assertions read: `tests/test_local_list.py` (equal ingredients add up and a recipe counts once, no-number amounts stay apart, g to kg, scaling), `tests/test_shopping_copy.py` (repeat copy keeps identity, update on a changed quantity, missing and colliding ids reported, staples skipped). Not read in full: the Bring! compact-plan tests and the to-do entity test.

## Open gaps

- [ ] Free items (`customItems`) were not tried against the cloud (AGENTS.md).
- [ ] Test bodies of `tests/test_shopping_copy.py` and `tests/test_local_list.py` were not read in full.

## Files

- tests/test_local_list.py
- tests/test_shopping_copy.py
- tests/test_account.py
- custom_components/monsieur_cuisine_cloud/shopping_sync.py
- custom_components/monsieur_cuisine_cloud/todo.py
- custom_components/monsieur_cuisine_cloud/recipe_panel.py
