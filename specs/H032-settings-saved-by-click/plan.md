# Plan

- `smart_setup.py`: errors of the sync form at `base`, because the frontend shows none inside a section; section unfolded after an error; typed values as suggestions; failed syncs become errors; step `sync_never`.
- `connect.py`: `sync_new_household` starts at zero and restores the time after a failure. The page `/mc-connect` and the form share it.
- `strings.json`, `translations/`: field names moved into the section, new messages.
- `kitchen_store.py`, `__init__.py`: the local client asks for the staples option.
- `tools/settings_ha_playwright.py`: the runner, on top of `screens_ha_playwright.py` and `sync_ha_playwright.py`. The simulated household answers the relay, the simulated cloud pairs a Smart.
