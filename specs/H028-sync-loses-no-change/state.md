# State

Owner: HA (this repository). Implemented on 2026-12-30, planned for 2.11.1.

- SC-01: on `main` 5b3b827, 9 of the 11 tests in `test_sync_conflicts.py` fail; the other two guard behaviour that was right. All pass with the change.
- SC-02: passed locally on 2026-12-30 with Home Assistant 2026.11.3; the pictures were looked at. With the integration from `main` the run stops at the first conflict.
- Not checked: a real Firebase project, IHateCooking's own backend code, and a real household.
