# Plan H023

Remove the `switch_device` branch and `_switch_on_behalf` from `chat_relay.py`. Move `SwitchRefused` into `chat_relay.py` as `RelayRefused` for the link-recipe path. Delete `device_switch.py` and its tests. Remove the switchable step from `smart_setup.py` and its strings, and drop the stored list on save. Update H009 to say that switching was removed.
