# Tasks H015

## Evidence

- [x] FR-01 `tests_ha/test_flow_tokens.py` (`test_a_token_works_inside_its_lifetime_and_not_after`, `test_forget_removes_every_trace_of_a_flow`).
- [x] FR-02 `tests_ha/test_flow_tokens.py` (`test_too_many_wrong_tokens_drop_the_flow_token`, `test_wrong_guesses_for_an_unknown_flow_leave_nothing_behind`).
- [x] FR-03 `tests/test_security_hygiene.py` (`test_the_secrets_file_is_created_private`, `test_an_existing_loose_secrets_file_is_tightened_and_rewritten`).
- [x] FR-04 `tests/test_security_hygiene.py` (`test_the_crypto_module_names_the_protocol_constraint_and_has_no_placeholder`).
- [x] FR-05 `tests_ha/test_flow_tokens.py` (`test_a_token_is_never_written_to_the_log`).
- [x] FR-06 `tests_ha/test_security_regressions.py` (`test_the_address_guard_refuses_private_mapped_nat64_and_site_local`, `test_the_cover_view_requires_a_logged_in_user`, `test_a_skill_name_cannot_traverse_paths`, `test_relay_switch_jobs_stay_inside_the_allowlist`, `test_diagnostics_redact_tokens_and_identifiers`).

## Files

- custom_components/monsieur_cuisine_cloud/http.py
- custom_components/monsieur_cuisine_cloud/config_flow.py
- tools/mc_cli.py
- tools/grpc_status.py
- custom_components/monsieur_cuisine_cloud/mcbridge/crypto.py
- custom_components/monsieur_cuisine_cloud/flow_tokens.py
- tests_ha/test_flow_tokens.py
- tests/test_security_hygiene.py
- tests_ha/test_security_regressions.py
