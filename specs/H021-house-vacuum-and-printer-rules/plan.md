# Plan

`home_devices.device_readings` maps the vacuum's HA state to `docked`: "docked" is true, "cleaning", "returning" and "paused" are false, anything else is left out. `device_switch.refusal` refuses printers by name before the action check, with the same words as backend/functions/src/device-switch.ts (`PRINTER`). The switch relay already calls `refusal`, so no relay change is needed.
