# Plan

- `firebase_sync.py`: `sync` notes for each sent entry the time under which the server stores it (`echoes`). `_apply_pull` compares everything else by age. Change times are read before the request and compared afterwards; what differs is stamped just after the sync (`_send_next_time`).
- `firebase_sync.py`: `sinceMs` reaches back `PULL_OVERLAP_MS`, or `LOOK_BACK_MS` every `LOOK_BACK_EVERY_MS`. One hour on every poll keeps the reads in Firestore small; the long look back runs four times a day.
- `kitchen_store.py`: new entries get `firebaseId` when they are created and are entered in `id_map`. `_alloc_id` skips numbers in use. `sync_lock` keeps syncs apart.
- The harness tests use a small backend with the rules and the clock of `executeHaSyncDelta`. The Playwright run uses the same rules over HTTP.
