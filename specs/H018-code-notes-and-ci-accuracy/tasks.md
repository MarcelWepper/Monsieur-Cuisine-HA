# Tasks H018

- [x] FR-01 `tests/test_documentation.py` (`test_code_comments_name_only_documents_that_exist`); the sign-in text was compared with `async_step_method` and `JwtAuth`
- [x] FR-02 `tests/test_documentation.py` (`test_the_source_strings_and_translations_have_the_same_keys`)
- [x] FR-03 `tests/test_status_frame.py`, `tests_ha/test_llm_api.py` pass without the removed code
- [x] FR-04 `tests/test_workflow_supply_chain.py` (`test_ci_runs_home_assistant_at_or_above_the_supported_minimum`); `tools/real_ha_playwright.py` passed 11 of 11 locally with Home Assistant 2026.11.3 on 2026-12-21
- [x] FR-05 `tests/test_workflow_supply_chain.py` (`test_dependabot_finds_the_python_pins_that_ci_installs`)
- [x] FR-06 `tests/test_workflow_supply_chain.py` (`test_every_action_is_pinned_to_a_commit_sha`); the three SHAs were compared with the release tags
- [x] SC-02 Dependabot's pip run after the merge succeeded on 2026-12-22

## Files

- .github/dependabot.yml
- .github/workflows/tests.yml
- .github/workflows/hacs.yml
- .github/workflows/hassfest.yml
- .github/workflows/release.yml
- .gitignore
- requirements_test.txt
- custom_components/monsieur_cuisine_cloud/config_flow.py
- custom_components/monsieur_cuisine_cloud/kitchen_store.py
- custom_components/monsieur_cuisine_cloud/llm_api.py
- custom_components/monsieur_cuisine_cloud/strings.json
- custom_components/monsieur_cuisine_cloud/mcbridge/account.py
- custom_components/monsieur_cuisine_cloud/mcbridge/auth.py
- custom_components/monsieur_cuisine_cloud/mcbridge/client.py
- custom_components/monsieur_cuisine_cloud/mcbridge/payload.py
- custom_components/monsieur_cuisine_cloud/mcbridge/status.py
- custom_components/monsieur_cuisine_cloud/mcbridge/steps.py
- tests/test_account.py
- tests/test_documentation.py
- tests/test_status_frame.py
- tests/test_workflow_supply_chain.py
- tests_ha/test_cov_mcbridge_core.py
- tests_ha/test_cov_mcbridge_gaps.py
- tests_ha/test_cov_v2_local_first.py
