# Tasks H028

- [x] FR-01 `tests_ha/test_sync_conflicts.py` (`test_the_newer_app_change_wins_when_both_sides_changed`, `test_the_newer_change_in_home_assistant_wins`)
- [x] FR-02 `tests_ha/test_sync_conflicts.py` (`test_a_new_installation_overwrites_nothing`, `test_recipes_of_an_older_version_keep_their_shared_number`)
- [x] FR-03 `tests_ha/test_sync_conflicts.py` (`test_a_change_sent_late_by_the_app_arrives`, `test_repeated_entries_change_nothing`)
- [x] FR-04 `tests_ha/test_sync_conflicts.py` (`test_changes_made_during_a_sync_are_sent_by_the_next_one`)
- [x] FR-05 `tests_ha/test_sync_conflicts.py` (`test_notes_use_the_apps_recipe_id`)
- [x] FR-06 `tests_ha/test_sync_conflicts.py` (`test_a_recipe_saved_here_is_not_written_back_to_the_account`)
- [x] SC-02 `tools/sync_ha_playwright.py`, CI job `relay-browser`

## Files

- .github/workflows/tests.yml
- custom_components/monsieur_cuisine_cloud/firebase_sync.py
- custom_components/monsieur_cuisine_cloud/kitchen_store.py
- tests_ha/test_firebase_pages.py
- tests_ha/test_firebase_sync.py
- tests_ha/test_sync_conflicts.py
- tools/panel_ha_playwright.py
- tools/sync_ha_playwright.py
