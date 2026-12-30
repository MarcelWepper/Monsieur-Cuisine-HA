# State

Owner: HA (this repository). Implemented on `dev` on 2026-12-30, in review, not released.

- SC-01: passed locally on 2026-12-30. All twelve cases in `tests_ha/test_open_faults.py` fail against `dev` at bea9f63.
- SC-02: passed locally on 2026-12-30: unit tests (375), Home Assistant tests (318, 95 % coverage), service tests (9), smoke test (17), strict typing and the four runners in a real Home Assistant 2026.11.3. The browser tests of the panels run in CI; their files did not change.
- Open: FR-07 is tested with a simulated cloud only. No app calls the service yet.
