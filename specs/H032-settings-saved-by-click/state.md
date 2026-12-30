# State

Owner: HA (this repository). Implemented on `dev` on 2026-12-30, in review, not released.

- SC-01: passed locally on 2026-12-30 with Home Assistant 2026.11.3: 15 steps in German at phone size and 15 in English on a computer.
- SC-02: passed locally on 2026-12-30: unit tests (375), Home Assistant tests (321, 95 % coverage), service tests (9), smoke test, strict typing and all five runners in a real Home Assistant. The browser tests of the panels run in CI; their files did not change.
- The six new or changed cases in `tests_ha/` fail against `dev` at 25c112c.
- Open: Lidl's own sign-in page, the browser helper and a QR code from a photo are not part of the runner.
