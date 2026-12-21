# H007 tasks

Mapping is by test name. [x] means a test with a matching name exists and its body was not yet read in full. [ ] means no test shown.

- [x] FR-01 `tests_ha/test_wake.py::test_sleeping_smart_is_power_cycled` (body read: `turn_off` then `turn_on`) and new `test_the_plug_stays_off_for_twenty_seconds_and_always_comes_back_on` (2026-12-21, passes: 20 s pause, and the plug is switched back on when the caller gives up)
- [x] FR-02 `tests_ha/test_wake.py::test_plug_stays_on_unless_it_shows_a_sleeping_smart`, `test_plug_stays_on_during_a_programme`
- [x] FR-03 `tests_ha/test_wake.py::test_the_threshold_is_an_option`
- [x] FR-04 `tests_ha/test_wake.py::test_wake_requires_plug_control`, `test_configure_offers_pairing_and_waking`
- [x] FR-05 `tests/test_callback_flow.py::test_unanswered_wake_step_is_finished_with_waking_off`

## Test bodies read

2026-12-21, assertions read: `tests_ha/test_wake.py` (turn off then on for a sleeping reading, plug left on otherwise, threshold 3 W by default and an option, `Unauthorized` without control rights, caller context passed to both calls). The 20 s pause is asserted by the new test `test_the_plug_stays_off_for_twenty_seconds_and_always_comes_back_on`.

## Open gaps

- [ ] `wake.py` changed in origin/main (#1); the mapping was written against the pulled version and not rechecked line by line.
- [ ] A plug that reports small changes late has no test.

## Files

- tests_ha/test_wake.py
- tests/test_callback_flow.py
- custom_components/monsieur_cuisine_cloud/wake.py
