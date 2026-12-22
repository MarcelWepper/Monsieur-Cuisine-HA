# Tasks H019

- [x] FR-01, FR-02 `tools/panel_ha_playwright.py`
- [x] FR-03 `tools/lidl_cloud_fixture.py`; `tests/test_lidl_cloud_fixture.py` (`test_the_client_stays_inside_the_contract`, `test_requests_outside_the_contract_are_recorded`, `test_documented_refusals_are_no_violation`)
- [x] FR-04 `tests/test_lidl_cloud_fixture.py` (`test_ci_clicks_through_the_panel_in_a_real_home_assistant`)
- [x] SC-01 Passed 12 of 12 checks with Home Assistant 2026.11.3 on 2026-12-22, locally and in the CI job `relay-browser` of pull request 16, without a violation
- [x] SC-02 Three faults put in by hand on 2026-12-22 made it fail at the expected step: `servingSizeId` sent as a number, other lists not restored after leaving the favourites, planner move with the recipe id

## Files

- .github/workflows/tests.yml
- tests/test_lidl_cloud_fixture.py
- tools/lidl_cloud_fixture.py
- tools/panel_ha_playwright.py
