# H004 tasks

Mapping is by test name. [x] means a test with a matching name exists and its body was not yet read in full. [ ] means no test shown.

- [x] FR-01 `tests/test_encrypted_bookmarks.py`
- [x] FR-02 `tests/test_encrypted_bookmarks.py::test_remove_from_favourites_force_deletes` (body read: after the `forceDelete` call the recipe is put back into lists 42 and 43).
- [x] FR-03 `tests/test_encrypted_bookmarks.py::test_favourites_list_leaves_out_recipes_of_other_lists`
- [x] FR-04 `tests/test_smart_requests.py::test_refused_favourites_are_not_requested_again_for_ten_minutes`
- [x] FR-05 `tests/test_client_planner.py`, `tests_ha/test_planner.py::test_weekly_planner_actions_and_refresh`
- [x] FR-06 `tests/test_plan_list_roundtrip.py`
- [x] FR-07 `tests/test_account.py::test_planner_event_*`, `test_planner_events_*`

## Test bodies read

2026-12-21, assertions read: `tests_ha/test_planner.py` (add, move and remove build the documented calls; too far and too old days raise `planner_write_failed`), `tests/test_plan_list_roundtrip.py` (events per local day, 30-day chunks, DST fold), `tests/test_encrypted_bookmarks.py` (favourites view, memberships, re-add after `forceDelete`). Not read in full: `tests/test_client_planner.py`, `tests/test_account.py`.

## Open gaps

- [ ] Planner writes on `mc-api` are not verified live; they need Marcel's yes.
- [ ] Test bodies of `tests/test_client_planner.py`, `tests_ha/test_planner.py` and `tests/test_plan_list_roundtrip.py` were not read in full.
- [ ] Fixed 2026-12-21: `test_all_llm_tools_invocation` used the fixed date 2026-12-13, which the planner now rejects. The dates are relative to today.

## Files

- tests/test_encrypted_bookmarks.py
- tests/test_client_planner.py
- tests/test_plan_list_roundtrip.py
- tests/test_smart_requests.py
- tests_ha/test_planner.py
- tests_ha/test_cov_llm_chat_http_misc.py
- custom_components/monsieur_cuisine_cloud/recipe_panel.py
- custom_components/monsieur_cuisine_cloud/calendar.py
