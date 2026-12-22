# Plan H023

1. Relay: remove the `switch_device` branch and `_switch_on_behalf`. Move `SwitchRefused` into `chat_relay.py` as `RelayRefused`. Delete `device_switch.py`.
2. Options: remove the shared and switchable steps in `smart_setup.py` and their strings. Drop both stored lists on save.
3. Devices: delete `home_devices.py`, the device push in `__init__.py` and the `devices` argument of the Firebase sync (`firebase_sync.py`, `coordinator.py`).
4. Tests and browser script: remove the device tests and the device checks. Keep the connector and relay checks.
5. H009 names the removed code as history only.
