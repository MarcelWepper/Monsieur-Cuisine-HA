# Tasks H023

- [x] FR-01 Der Zweig für `switch_device` ist entfernt. Kein Test dafür, weil es den Zweig nicht mehr gibt.
- [x] FR-02 `tests_ha/test_chat_relay.py` (`test_link_recipe_waits_for_existing_export`)
- [x] FR-03 `tests_ha/test_sync_status.py` (Formularfelder der verbundenen Sync-Seite ohne Gerätelisten)
- [x] FR-04 Gerätefreigabe entfernt. Kein Test dafür, weil das Modul fehlt.
- [x] FR-05 `tests_ha/test_chat_relay.py` (`test_recipe_preview_uses_existing_dry_run_service`)
- [x] SC-02 `tests_ha/test_sync_status.py` (Formularfelder der verbundenen Sync-Seite ohne Gerätelisten)
- [x] SC-03 `tools/real_ha_playwright.py` (Verbindung wird wieder getrennt)

## Files

- custom_components/monsieur_cuisine_cloud/chat_relay.py
- custom_components/monsieur_cuisine_cloud/smart_setup.py
- custom_components/monsieur_cuisine_cloud/__init__.py
- custom_components/monsieur_cuisine_cloud/coordinator.py
- custom_components/monsieur_cuisine_cloud/firebase_sync.py
- custom_components/monsieur_cuisine_cloud/strings.json
- custom_components/monsieur_cuisine_cloud/translations/de.json
- custom_components/monsieur_cuisine_cloud/translations/en.json
- tests_ha/conftest.py
- tests_ha/test_sync_status.py
- tools/real_ha_playwright.py
- specs/H009-firebase-relay/
- specs/H023-remove-device-switching-from-integration/
- specs/README.md
