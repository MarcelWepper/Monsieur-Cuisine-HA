# H002 Live status and kitchen sensors

Status: shipped; the spec was written after the fact. Linked: HACS spec 027 (hacs/default PR 16144).

## Scope

Module: `coordinator.py`, `sensor.py`, `binary_sensor.py`, `entity.py`, `kitchen_store.py` and the live-status decoder in `mcbridge/`. The integration reads the Smart through the cloud (gRPC stream plus polling) and exposes state, step and timers as Home Assistant entities.

## User Scenarios & Testing

### 1. The kitchen shows what the Smart does (Priority: P1)

Given a paired Smart that is cooking, when it sends status frames, then the entities show recipe, step, mode, target temperature, speed and the timer, with countdown and elapsed time kept apart. A pause, stop or stale state never reports a completion.

Independent test: `tests/test_live_status.py`, `tests/test_status_frame.py`, `tests/test_kitchen_status.py` (FR-01, FR-05).

### 2. The stream drops and returns (Priority: P1)

Given the live channel breaks, when the watchdog rebuilds it with a fresh token, then replayed running or done messages are not shown as new events and the connection state follows the newest evidence.

Independent test: `tests/test_live_reconnect.py`, `tests/test_connection_evidence.py` (FR-02, FR-03).

### 3. Appliances come and go (Priority: P2)

Given a Compact and a Smart on one account, when one is added or removed, then entities appear or leave and an empty answer removes nothing. Models other than Compact and Smart are ignored.

Independent test: `tests/test_live_multi_device.py`, `tests_ha/test_devices.py` (FR-04, FR-06).

## Edge cases

- A Smart in standby reports nothing, and the cloud may keep showing it as connected for about 15 minutes (AGENTS.md). Entity behaviour in standby is not specified (FR-07).

## Out of scope

Recipe data (H003), shopping (H005), the cooking page (H006). A Smart in standby reports nothing; waking is H007.

## Requirements

- FR-01 Status frames and extra info decode into one status, whatever the source (TLV frame, JSON with `main`, MC3 frame, MC30 field names). The tolerant decoder never raises and records what it could not read in `problems`. The strict MC3 frame parser raises `McStatusError` for a malformed frame.
- FR-02 Connection state follows the freshest evidence: a newer explicit disconnect is visible, a missing poll status is unknown, partial frames keep the recipe until a disconnect.
- FR-03 The stream has a keepalive. The watchdog rebuilds it with a fresh token. Replayed running/done messages after a reconnect are discarded.
- FR-04 Compact and Smart are kept apart. Unknown models stay ignored.
- FR-05 Countdown and elapsed are distinct. A finished step and the final recipe each notify once in the selected language. Pause, stop, stale and reconnect do not emit completion. A state expires without another push.
- FR-06 A new appliance gets entities and a removed one leaves. An empty answer removes nothing.
- FR-07 A live state older than `LIVE_STALE_AFTER` (10 minutes) expires without another push: the data is cleared and the last usable time is kept. A Smart in standby reports nothing and the cloud may show it as connected for about 15 minutes (AGENTS.md).

## Success criteria

- SC-01 Unit tests decode recorded frames and sequences without a live Smart (FR-01 to FR-05).
- SC-02 Live evidence on Marcel's Smart is recorded in AGENTS.md (2026-12-10, 2026-12-11), not by an automated test.
