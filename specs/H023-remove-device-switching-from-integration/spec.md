# H023 The integration stops switching and sharing house devices

Status: in progress (branch `claude/remove-pr20-devices`, pull request 22). Linked: Spec 064 in IHateCooking (Home Assistant direct in the app, pull request 46), H021 (reverted), H009 (relay and sync).

## Scope

Marcel-Rene decided on 22.12.2026: the integration concentrates on cooking and Monsieur Cuisine, and it is not a proxy for devices. The app talks to Home Assistant itself (Spec 064). So the integration no longer switches devices for the app, no longer offers a list of devices to switch, and no longer shares devices or house-role values with IHateCooking.

Cooking keeps what it needs: recipes, Monsieur Cuisine state and cooking details, the chat relay for the assistant, Bring! and Lidl.

## User Scenarios

1. Cooking keeps working (P1): recipes, Monsieur Cuisine, Bring!, Lidl and the cooking details are unchanged.
2. Existing installations still load (P1): an entry with the old device lists keeps loading. The lists are dropped on the next save.

## Requirements

- FR-01 The relay no longer handles `switch_device` jobs. Recipe and chat jobs stay as they are.
- FR-02 `device_switch.py` is removed. The refusal reason for link-recipe jobs moves to `chat_relay.py` as `RelayRefused`.
- FR-03 The options no longer offer "Devices the app may switch" or "Share devices with IHateCooking". Saving drops the stored lists (`switchable_device_ids`, `shared_device_ids`).
- FR-04 `home_devices.py` is removed. The sync no longer sends a `devices` set, and the device push on state change is gone.
- FR-05 Sync, relay and Monsieur Cuisine data keep working without the device set.

## Out of scope

- Releases, version tags, installation and restarts. A version with this change is not released before the app build of Spec 064 (pull request 46) is on the iPhone.

## Success criteria

- SC-01 The tests in `tests_ha` and `tests` pass, except the 15 chat-relay errors that already occur on `main` (missing `hassil` in this environment).
- SC-02 A saved `switchable_device_ids` or `shared_device_ids` entry does not break loading.
- SC-03 The browser acceptance script no longer sends device lists and still checks the connector.
