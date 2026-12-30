# Tasks H032

- [x] FR-01 `tools/settings_ha_playwright.py`, `.github/workflows/tests.yml`
- [x] FR-02 `tools/settings_ha_playwright.py`, which finds each field by its translated name
- [x] FR-03 `tests_ha/test_sync_status.py` (`test_manual_fields_are_read_from_the_advanced_section`)
- [x] FR-04 `tests_ha/test_firebase_sync.py` (`test_options_coordinator_service_and_diagnostics_redaction`)
- [x] FR-05 `tests_ha/test_sync_status.py` (`test_a_new_connection_sends_everything_again`)
- [x] FR-06 `tests_ha/test_sync_status.py` (`test_connected_shows_status_without_address_or_key`)
- [x] FR-07 `tests_ha/test_sync_status.py` (`test_an_expired_session_does_not_break_the_lidl_sync_form`)
- [x] FR-08 `tests_ha/test_local_shopping.py` (`test_staples_stay_off_the_kitchens_own_list_when_chosen`)

## Files

- .github/workflows/tests.yml
- custom_components/monsieur_cuisine_cloud/__init__.py
- custom_components/monsieur_cuisine_cloud/connect.py
- custom_components/monsieur_cuisine_cloud/kitchen_store.py
- custom_components/monsieur_cuisine_cloud/smart_setup.py
- custom_components/monsieur_cuisine_cloud/strings.json
- custom_components/monsieur_cuisine_cloud/translations/de.json
- custom_components/monsieur_cuisine_cloud/translations/en.json
- docs/real-ha-qa.md
- tests_ha/test_firebase_sync.py
- tests_ha/test_local_shopping.py
- tests_ha/test_sync_status.py
- tools/lidl_cloud_fixture.py
- tools/panel_ha_playwright.py
- tools/screens_ha_playwright.py
- tools/settings_ha_playwright.py
- tools/sync_ha_playwright.py
