# State

Owner: HA (this repository). Last step: user scenarios and plan written; the date-dependent test in `tests_ha/test_cov_llm_chat_http_misc.py` was made relative (today +1 and +2 days) and passes.

Evidence: Unit 329 passed (`tests`), tests_ha 207 passed, mypy strict clean on 54 source files, browser tests 20 of 20 passed (`tools/browser_tests.sh`, Chromium and WebKit, 390 px, de and en), `tests/ha_runtime_smoke.py` 16 OK, all on 2026-12-21. `tools/real_ha_playwright.py` (isolated real Home Assistant 2026.10.4 with simulated Firebase, conversation provider and Smart transport) passed 11 of 11 checks locally on 2026-12-21, exit 0, no secrets in the log.

Next: no open task. The planner writes were verified live on 2026-12-21 (tasks.md).
