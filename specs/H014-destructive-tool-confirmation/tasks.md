# Tasks H014

## Evidence

- [x] FR-01 `tests_ha/test_llm_confirmation.py` (`test_a_code_is_bound_to_its_arguments_user_and_lifetime`, `test_a_code_from_a_later_user_turn_acts_once`).
- [x] FR-02 `tests_ha/test_llm_confirmation.py` (`test_the_first_call_changes_nothing_and_returns_a_code`, `test_removing_a_planner_entry_and_replacing_a_recipe_also_ask`).
- [x] FR-03 `tests_ha/test_llm_confirmation.py` (`test_the_same_turn_cannot_confirm_its_own_call`, `test_without_a_turn_id_the_code_needs_a_pause`).
- [x] FR-04 `tests_ha/test_llm_confirmation.py` (`test_the_prompt_names_the_code_and_calls_fetched_text_data`).
- [x] FR-05 Decided by HA: own confirmation code; Home Assistant's `destructive` annotation is only a hint.

- [x] FR-03 A slow answer cannot confirm its own call either (`test_the_same_turn_cannot_confirm_its_own_call`).

## Files

- custom_components/monsieur_cuisine_cloud/llm_api.py
- custom_components/monsieur_cuisine_cloud/skills.py
- docs/HOW-IT-WORKS.md
- CHANGELOG.md
- tests_ha/test_llm_confirmation.py
- tests_ha/test_cov_llm_chat_http_misc.py
