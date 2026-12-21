# H009 tasks

Mapping is by test name and not yet confirmed against the test bodies. [x] means a test with a matching name exists. [ ] means not yet shown.

- [x] FR-01 `tests/test_firebase_sync.py::test_sync_pushes_and_pulls_all_six_collections_with_bearer_token`, `test_recipe_roundtrip_ha_to_firebase_and_back`
- [x] FR-02 `tests_ha/test_firebase_sync.py::test_firebase_sync_conflict_tombstones_echo_and_errors`, `test_apply_pull_merges_conflicts_and_all_collection_types`
- [x] FR-03 `tests/test_firebase_sync.py::test_chunked_push_respects_zod_batch_limits`, `tests_ha/test_firebase_sync.py::test_sync_chunks_large_recipe_pushes`
- [x] FR-04 `tests/test_firebase_sync.py::test_token_and_url_validation`, `test_auth_error_never_leaks_bearer_token`, `tests_ha/test_chat_relay.py::test_local_emulator_may_use_plain_http`
- [x] FR-05 `tests_ha/test_firebase_sync.py::test_firebase_sync_conflict_tombstones_echo_and_errors` (body read: 500, invalid JSON, network error, wrong shape and 401/403 raise `FirebaseSyncError`/`FirebaseAuthError`) and new `test_a_failed_sync_keeps_local_data_and_the_last_sync_time` (2026-12-21, passes). `tests_ha/test_sync_status.py` covers only the options-flow connection screen.
- [x] FR-06 and FR-09 `tests_ha/test_chat_relay.py::test_relay_does_not_start_with_incomplete_saved_options`, `test_relay_reconciles_saved_options`; browser run in spec 027 T006
- [x] FR-07 and FR-08 `tests_ha/test_chat_relay.py::test_relay_rechecks_permissions_after_poll` (body read), new `test_relay_runs_only_for_an_active_non_admin_account` (admin, inactive, system) and `test_relay_agent_must_be_a_running_conversation_entity_the_account_may_control` (2026-12-21, pass); 
- [x] FR-10 `tests_ha/test_chat_relay.py::test_relay_url_uses_the_matching_firebase_function`, `test_relay_url_rejects_non_firebase_sync_urls`
- [x] FR-11 `tests_ha/test_home_devices.py::test_only_kitchen_kinds_are_shareable`, `test_build_lists_only_ticked_shareable_devices`, `test_build_caps_the_set_and_trims_long_names`
- [x] FR-12 `tests_ha/test_device_switch.py::test_refusal_needs_the_allowlist_and_a_known_action`
- [x] FR-13 `tests_ha/test_device_switch.py::test_name_lock_refuses_locks_alarms_doors_and_gates_as_plain_switches`, `test_heating_is_never_switched_on_but_can_be_switched_off`, `test_vacuum_start_pause_return_call_their_services_and_on_is_refused`
- [x] FR-14 `tests_ha/test_home_devices.py::test_disconnect_clears_everything_best_effort`, `test_disconnect_clears_switchable_devices_too`
- [x] FR-15 `tests_ha/test_connect.py::test_connect_needs_an_admin`, `test_connect_keeps_the_old_settings_when_rejected`, `test_connect_stores_the_token_and_reloads`
- [x] FR-16 new `tests_ha/test_chat_relay.py::test_relay_polls_with_the_documented_waits_and_pauses_ten_seconds_after_trouble` (2026-12-21, passes). The 30 s sync timeout is asserted by new `tests_ha/test_firebase_sync.py::test_the_data_sync_request_times_out_after_thirty_seconds`.

## Isolated real Home Assistant run

2026-12-21, `tools/real_ha_playwright.py`, 11 of 11 PASS: Local Kitchen entry appears, Configure opens the sync and relay forms, connector setup sends a sync request while the relay stays off, an explicitly shared device reaches the fixture, a missing identity is rejected and a legacy entry without an agent never polls, saving relay options starts, stops and resumes polling without a restart, a fresh explicit agent handles chat and a permitted Smart action with the dedicated account's context, a private recipe without read permission produces no second Smart command, account revocation denies a queued chat and stops polling, disconnect clears connector and shared devices, and the worker exits cleanly. This covers FR-06 to FR-09 and FR-14 against simulated services only (SC-02), not production.

## Open gaps

- [x] Idempotent duplicate pushes, clock skew, more than one page of pulled changes, two concurrent writers and old app versions are decided by the server (`backend/functions/src/haSync.ts` in IHateCooking). They are outside this repository (Marcel, 2026-12-21: the app and backend are not part of this work). This client sends ids and `sinceMs` and keeps its own data when a sync fails (FR-02, FR-05). The spec's Out of scope section says so.
- [ ] An exposed Firebase connector token on the board still needs rotation (IHateCooking spec 027). Nothing in this repository can do it; Marcel or the backend owner must.

## Files

- tests_ha/test_chat_relay.py
- tests_ha/test_connect.py
- tests_ha/test_firebase_sync.py
- tests_ha/test_device_switch.py
- tests_ha/test_home_devices.py
- custom_components/monsieur_cuisine_cloud/chat_relay.py
