# Tasks H016

## Evidence

- [x] FR-01 `tests/test_workflow_supply_chain.py` (`test_every_action_is_pinned_to_a_commit_sha`).
- [x] FR-02 `tests/test_workflow_supply_chain.py` (`test_every_workflow_defaults_to_read_only`, `test_only_the_release_job_may_write`).
- [x] FR-03 `tests/test_workflow_supply_chain.py` (`test_dependabot_watches_actions_and_pip`); file `.github/dependabot.yml`.
- [x] FR-04 Decided by HA: no `grpcio` upper bound, Home Assistant pins it; the `habluetooth` pin stays (`test_the_bluetooth_pin_of_the_ha_job_stays`).

## Files

- .github/workflows/tests.yml
- .github/workflows/hacs.yml
- .github/workflows/hassfest.yml
- .github/workflows/release.yml
- custom_components/monsieur_cuisine_cloud/manifest.json
- .github/dependabot.yml
- tests/test_workflow_supply_chain.py
