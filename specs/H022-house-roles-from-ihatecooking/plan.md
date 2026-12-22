# Plan

`house_roles.py` validates the assignments and reads the values of the assigned device's family (the entities of its Home Assistant device). `home_devices.build_home_devices` adds the role devices to the shared set. `async_push_shared_devices` keeps the roles from each answer for the next push, in `hass.data`.
