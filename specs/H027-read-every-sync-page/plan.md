# Plan

- `firebase_sync.py`: `_remaining_pages` follows the cursor after the last push request. `sync` merges the pages before `_apply_pull`.
- `kitchen_store.py`: new stores carry `firebase_sync.all_pages_read`. A store without it that has synced before gets one pull from 0 (`catch_up`).
- `catch_up` compares strictly by age even when the cloud has priority, because taking over an entry of the same age could replace appliance details with the simpler app version.
- The harness tests use fake answers. The check against the backend code runs by hand, since that repository is private.
