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

- [x] Planner writes on `mc-api` were verified live on 2026-12-21 with Marcel's yes and his own Lidl account (there is no Lidl test environment): add (`POST api/v1/users/weeklyPlanner`) showed in the calendar on the chosen day, move (`PATCH`, entry id from the planner read) showed on the new day, remove (`PATCH`, `status` false) left the planner empty. Entry id and day came from the planner read. Note: `get_weekly_planner` and the coordinator read only today up to, not including, today + 30 days (`PLANNER_WINDOW_DAYS`); an entry on today + 30 exists in the cloud and the calendar but is not listed there, so it has no visible entry id until the window reaches it.
- [x] Assertions of `tests/test_client_planner.py`, `tests_ha/test_planner.py` and `tests/test_plan_list_roundtrip.py` read in full on 2026-12-21: request bodies for add and change, add, move and remove calls with the entry id, `planner_write_failed` for days outside the window, local days across DST and 30-day chunks.
- [x] Fixed 2026-12-21: `test_all_llm_tools_invocation` used a fixed date which the planner now rejects. The dates are relative to today.

## Files

- tests/test_encrypted_bookmarks.py
- tests/test_client_planner.py
- tests/test_plan_list_roundtrip.py
- tests/test_smart_requests.py
- tests_ha/test_planner.py
- tests_ha/test_cov_llm_chat_http_misc.py
- custom_components/monsieur_cuisine_cloud/recipe_panel.py
- custom_components/monsieur_cuisine_cloud/calendar.py
