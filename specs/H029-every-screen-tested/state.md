# State

Owner: HA (this repository). Implemented on `dev` on 2026-12-30, in review.

- SC-01: passed locally on 2026-12-30 with Home Assistant 2026.11.3; all 82 pictures were looked at.
- Before the change both tests in `test_local_kitchen_screens.py` fail: the planner has an empty name, and the difficulty comes back as another one without the categories.
- SC-02 is open. The workflow in IHateCooking has to install `dev` and start the runner; its rules need Marcel's yes for that change.
- Seen and left as it is: the two ways to sign in are cut off on a phone, where signing in does not work anyway.
