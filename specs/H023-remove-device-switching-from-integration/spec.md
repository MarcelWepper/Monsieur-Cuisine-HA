# H023 The integration stops switching and sharing house devices

Status: in progress (branch `claude/remove-pr20-devices`, pull request 22). Linked: Spec 064 in IHateCooking (Home Assistant direct in the app), H021 (reverted), H009 (relay).

## Scope

Marcel-Rene decided on 22.12.2026: the integration concentrates on cooking and Monsieur Cuisine, and it is not a proxy for devices. The app talks to Home Assistant itself (Spec 064). So the integration no longer switches devices for the app and no longer offers a list of devices the app may switch.

## User Scenarios

1. Cooking keeps working (P1): recipes, Monsieur Cuisine, Bring! and Lidl are unchanged.
2. Existing installations still load (P1): an entry that saved the old switchable list keeps loading. The list is dropped on the next save.

## Requirements

- FR-01 The relay no longer handles `switch_device` jobs. Other relay jobs (recipes, chat) stay as they are.
- FR-02 `device_switch.py` is removed. Its one remaining need, the refusal reason for link-recipe jobs, moves to `chat_relay.py` as `RelayRefused`.
- FR-03 The options step no longer offers "Devices the app may switch". Saving drops the stored list (`switchable_device_ids`).
- FR-04 Sharing devices with IHateCooking (`shared_device_ids`) stays unchanged in this spec.

## Out of scope

- Removing the sharing of devices (`home_devices.py`) and the house-role values. The app reads Home Assistant directly under Spec 064, so this follows in its own step after the app build.
- Releases, version tags, installation and restarts.

## Success criteria

- SC-01 Tests in `tests_ha` and `tests` pass. The 15 chat-relay errors that already occur on `main` (missing `hassil` in this environment) are the only exception.
- SC-02 A saved `switchable_device_ids` entry does not break loading (test).
