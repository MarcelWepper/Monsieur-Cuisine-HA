# State

Owner: HA (this repository). Last step: user scenarios and plan written; new test `tests_ha/test_config_flow.py::test_the_sign_in_state_token_has_sixteen_random_bytes` (FR-09).

Evidence: Unit 329 passed (`tests`), tests_ha 207 passed, mypy strict clean on 54 source files, browser tests 20 of 20 passed (`tools/browser_tests.sh`, Chromium and WebKit, 390 px, de and en), `tests/ha_runtime_smoke.py` 16 OK, all on 2026-12-21. `tools/real_ha_playwright.py` (isolated real Home Assistant 2026.10.4 with simulated Firebase, conversation provider and Smart transport) passed 11 of 11 checks locally on 2026-12-21, exit 0, no secrets in the log. Live pairing on iPhone was verified by Marcel on 2026-12-10 (AGENTS.md), not by an automated test.

Next: read the bodies of `tests/test_smart_requests.py`; add a browser test for the QR scan if one is wanted.
