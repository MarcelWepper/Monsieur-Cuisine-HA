# Tasks H011

## Evidence

- [x] FR-01 `tests/test_firebase_sync.py` (`test_a_foreign_host_never_receives_the_connector_token`, `test_the_project_host_and_the_emulator_are_accepted`).
- [x] FR-02 `tests_ha/test_chat_relay.py` (`test_relay_url_rejects_non_firebase_sync_urls`).
- [x] FR-03 `tests_ha/test_firebase_sync.py` keeps the refused-address cases of the options form and the Smart setup.
- [x] FR-04 `tests_ha/test_connect.py` (`test_connect_replaces_a_refused_saved_address_with_the_default`), `tests_ha/test_sync_url_issue.py`.
- [x] FR-05 Decided by HA as default: fixed host rule, no extra host list. Marcel may overrule.

## Files

- custom_components/monsieur_cuisine_cloud/firebase_sync.py
- custom_components/monsieur_cuisine_cloud/chat_relay.py
- custom_components/monsieur_cuisine_cloud/connect.py
- custom_components/monsieur_cuisine_cloud/smart_setup.py
- custom_components/monsieur_cuisine_cloud/config_flow.py
- custom_components/monsieur_cuisine_cloud/sync_url_issue.py
- custom_components/monsieur_cuisine_cloud/__init__.py
- custom_components/monsieur_cuisine_cloud/strings.json
- custom_components/monsieur_cuisine_cloud/translations/en.json
- custom_components/monsieur_cuisine_cloud/translations/de.json
- tests/test_firebase_sync.py
- tests_ha/test_firebase_sync.py
- tests_ha/test_chat_relay.py
- tests_ha/test_connect.py
- tests_ha/test_sync_url_issue.py
