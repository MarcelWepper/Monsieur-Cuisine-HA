# H009 plan

Client side only. The integration talks to `haSyncDelta` (data) and `haChatRelay` (jobs) with a connector token.

1. Data sync: `FirebaseSyncAdapter.sync` collects changes since `last_sync_ms` plus tombstones, pushes in chunks, pulls, merges by `updatedAtMs` and stores the server time only after a successful cycle.
2. Relay: `run_chat_relay` is a background task per entry. `_relay_identity` checks option, user and agent before each poll and again before each job. Jobs: chat, open recipe, switch.
3. Devices: `home_devices.build_home_devices` shares only ticked, shareable kinds. Switching was removed with H023 (device control moves to the app, Spec 064), the name rules and the action table.

Tests: `tests/test_firebase_sync.py` (stubbed Home Assistant), `tests_ha/` (harness), `tools/real_ha_playwright.py` (isolated real Home Assistant). Server behaviour is out of reach for these tests.
