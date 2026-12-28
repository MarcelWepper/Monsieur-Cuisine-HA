# Tasks H025

- [x] FR-01 `tests_ha/test_list_permissions.py` (all seven actions for a user without access, a read-only, an inactive and an unknown user, an admin and an automation; both favourites tools)
- [x] FR-02 `tests_ha/test_security_regressions.py` (`test_diagnostics_redact_tokens_and_identifiers`)
- [x] FR-03 `tests_ha/test_photo_ai_task.py`; `tests/ha_runtime_smoke.py` (`PhotoAITask`: public call and permission check on 2026.11.3)
- [x] FR-04 `tests_ha/test_photo_ai_task.py` (`test_the_panel_scan_reaches_the_preferred_entity_and_leaves_no_photo`, `test_an_unusable_answer_fails_and_removes_the_photo`, `test_the_media_browser_shows_no_photos`)
- [x] FR-05 `tests/test_firebase_sync.py` (existing `validate_sync_url` tests)
- [ ] Live check of a photo with `ai_task.google_ai_task` and a chat with `conversation.koch` before the release (AGENTS.md)

## Files

- custom_components/monsieur_cuisine_cloud/__init__.py
- custom_components/monsieur_cuisine_cloud/diagnostics.py
- custom_components/monsieur_cuisine_cloud/firebase_sync.py
- custom_components/monsieur_cuisine_cloud/media_source.py
- custom_components/monsieur_cuisine_cloud/pantry_index.py
- tests/ha_runtime_smoke.py
- tests_ha/test_cov_pantry_and_photo.py
- tests_ha/test_list_permissions.py
- tests_ha/test_photo_ai_task.py
- tests_ha/test_security_regressions.py
- .github/workflows/tests.yml
