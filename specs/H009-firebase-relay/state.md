# H009 state

Owner: HA (this repository). Last step: user scenarios, plan and task evidence written; new tests added on 2026-12-21: `test_a_failed_sync_keeps_local_data_and_the_last_sync_time`, `test_relay_runs_only_for_an_active_non_admin_account`, `test_relay_agent_must_be_a_running_conversation_entity_the_account_may_control`, `test_relay_polls_with_the_documented_waits_and_pauses_ten_seconds_after_trouble`.

Evidence: unit 326 passed, tests_ha all passed after the changes (see run in the session), mypy no issues on 54 source files. The browser tests, `tests/ha_runtime_smoke.py` (16 OK) and `tools/real_ha_playwright.py` (11 of 11, simulated services) also passed on 2026-12-21 and the browser and relay jobs run in CI.

Blocker: token rotation (spec 027). Server-side behaviour is outside this repository (tasks.md). Next: confirm remaining name-only mappings by reading test bodies. Release, HACS review and production evidence stay under IHateCooking spec 027.
