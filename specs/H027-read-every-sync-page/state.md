# State

Owner: HA (this repository). Implemented on 2026-12-30, planned for 2.11.1.

- SC-01: the 8 tests in `test_firebase_pages.py` fail on 2.11.0 and pass with the change.
- SC-02: checked by hand on 2026-12-30 over HTTP against `executeHaSyncDelta` of IHateCooking `dev` 222da35 with an in-memory Firestore: 450 recipes, 130 lists and 230 shopping items arrived, for a new store and for one from an older version. That in-memory Firestore needed a local fix, because it drops entries of the same age at a page boundary.
- Not checked: the Firestore emulator, a real Firebase project and a real household.
