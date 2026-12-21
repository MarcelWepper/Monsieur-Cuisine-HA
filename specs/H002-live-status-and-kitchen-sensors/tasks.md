# H002 tasks

Mapping is by test name. [x] means a test with a matching name exists and its body was not yet read in full. [ ] means no test shown.

- [x] FR-01 `tests/test_live_status.py`, `tests/test_status_frame.py`
- [x] FR-02 `tests/test_connection_evidence.py`
- [x] FR-03 `tests/test_live_reconnect.py`, `tests/test_kitchen_status.py::test_stream_reconnect_discards_replayed_running_and_done`
- [x] FR-04 `tests/test_live_multi_device.py`
- [x] FR-05 `tests/test_kitchen_status.py`
- [x] FR-06 `tests_ha/test_devices.py`
- [x] FR-07 `tests/test_kitchen_status.py::test_expiry_without_another_device_push` (body read: with a 10 ms stale limit the data is cleared, `last_usable` is kept and a later disconnect reading is `None`). The standby display itself was observed live and is not asserted.

## Test bodies read

2026-12-21, assertions read: `tests/test_connection_evidence.py` (explicit disconnect visible, missing poll status is `None`, partial frames keep the recipe until disconnect), `tests/test_kitchen_status.py` (countdown vs elapsed, one notification per step and per recipe in en and de, no completion after pause or stop, reconnect drops replayed running/done), `tests/test_live_reconnect.py` (keepalive options, watchdog rebuilds with a fresh token), `tests/test_live_multi_device.py`, `tests/test_live_status.py` (tolerant decoder records problems, strict frame raises, raw bytes to status), `tests_ha/test_devices.py`. Not read in full: `tests/test_status_frame.py`.

## Open gaps

- [x] `tests/ha_runtime_smoke.py` (16 tests, OK on 2026-12-21) is mapped: `test_kitchen_entities_publish_freshness_without_new_frames` backs FR-02 and FR-07 against real Home Assistant, `test_english_mode_display_preserves_legacy_state_keys` the state keys, `test_diagnostics_hold_no_credentials_or_ids` H010 FR-03.
- [x] Assertions of `tests/test_connection_evidence.py` and `tests/test_kitchen_status.py` read in full on 2026-12-21: a fresh push beats an old DISCONNECT poll, a newer explicit disconnect is visible, a missing poll status is unknown, partial frames keep the recipe until disconnect, one notification per finished step and per finished recipe in the chosen language, none after pause, stop, stale or reconnect, and expiry without a new push.

## Files

- tests/test_live_status.py
- tests/test_status_frame.py
- tests/test_connection_evidence.py
- tests/test_live_reconnect.py
- tests/test_live_multi_device.py
- tests/test_kitchen_status.py
- tests_ha/test_devices.py
- custom_components/monsieur_cuisine_cloud/coordinator.py
- custom_components/monsieur_cuisine_cloud/sensor.py
- custom_components/monsieur_cuisine_cloud/binary_sensor.py
- custom_components/monsieur_cuisine_cloud/kitchen_store.py
