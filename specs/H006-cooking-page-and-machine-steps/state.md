# State

Owner: HA (this repository). Last step: user scenarios and plan written.

Evidence: Unit 329 passed (`tests`), tests_ha 205 passed, mypy strict clean on 54 source files, browser tests 19 of 19 passed (`tools/browser_tests.sh`, Chromium and WebKit, 390 px, de and en), `tests/ha_runtime_smoke.py` 16 OK, all on 2026-12-21. `tools/real_ha_playwright.py` (isolated real Home Assistant 2026.10.4 with simulated Firebase, conversation provider and Smart transport) passed 11 of 11 checks locally on 2026-12-21, exit 0, no secrets in the log.

Next: run `tests/cooking_page_browser.cjs`; map the HA parts of IHateCooking spec 031 (guided cooking) to requirements once the other contributor commits `cooking_panel.py`.
