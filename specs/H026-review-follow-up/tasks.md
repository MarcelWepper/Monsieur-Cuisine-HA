# Tasks H026

- [x] FR-01 `tests_ha/test_list_permissions.py` (`test_the_cooking_status_tool_needs_read_access`)
- [x] FR-02 `tests/ha_runtime_smoke.py` (`PhotoAITask`), `tests_ha/test_photo_ai_task.py`
- [x] FR-03 `tests_ha/test_security_regressions.py` (`test_diagnostics_redact_tokens_and_identifiers`)
- [x] FR-04 README section read against `chat_relay.py` and `smart_setup.py` on 2026-12-28
- [x] FR-05 `tests_ha/test_skills.py` (`test_a_user_without_access_gets_no_household_details`)
- [x] FR-06 `tests_ha/test_list_permissions.py` (`test_copying_the_shopping_list_needs_both_lists`)
- [x] FR-07 `ruff check --select F` and `vulture` on 2026-12-28; every import from Home Assistant checked against the exports of 2026.11.3

## Files

- custom_components/monsieur_cuisine_cloud/__init__.py
- custom_components/monsieur_cuisine_cloud/binary_sensor.py
- custom_components/monsieur_cuisine_cloud/const.py
- custom_components/monsieur_cuisine_cloud/diagnostics.py
- custom_components/monsieur_cuisine_cloud/firebase_sync.py
- custom_components/monsieur_cuisine_cloud/http.py
- custom_components/monsieur_cuisine_cloud/kitchen_store.py
- custom_components/monsieur_cuisine_cloud/llm_api.py
- custom_components/monsieur_cuisine_cloud/pantry_index.py
- custom_components/monsieur_cuisine_cloud/recipe_fetch.py
- custom_components/monsieur_cuisine_cloud/recipe_services.py
- custom_components/monsieur_cuisine_cloud/runtime.py
- custom_components/monsieur_cuisine_cloud/sensor.py
- custom_components/monsieur_cuisine_cloud/skills.py
- custom_components/monsieur_cuisine_cloud/smart_setup.py
- tests/ha_runtime_smoke.py
- tests_ha/conftest.py
- tests_ha/test_cov_ha_gaps.py
- tests_ha/test_cov_llm_chat_http_misc.py
- tests_ha/test_list_permissions.py
- tests_ha/test_photo_ai_task.py
- tests_ha/test_security_regressions.py
- tests_ha/test_skills.py
