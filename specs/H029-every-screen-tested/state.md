# State

Owner: HA (this repository). Implemented on `dev` on 2026-12-30, planned for 2.11.1.

- SC-01: passed locally on 2026-12-30 with Home Assistant 2026.11.3; all 82 pictures were looked at.
- Before the change both tests in `test_local_kitchen_screens.py` fail: the planner has an empty name, and the difficulty comes back as another one without the categories.
- SC-02 passed on 2026-12-30: `dev` at 57aef2e on the test instance (Home Assistant 2026.11.3), 26 screens each on de-phone and en-computer, exit 0, run by the IHateCooking side on MacServer. `main` was installed again afterwards. The first attempt met an integration that was still loading, so the runner now waits up to two minutes for it.
- Seen and left as it is: the two ways to sign in are cut off on a phone, where signing in does not work anyway.
