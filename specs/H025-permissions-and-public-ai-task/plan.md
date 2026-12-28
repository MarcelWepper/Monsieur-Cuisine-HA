# Plan

- `__init__.py`: one helper, `_check_caller`, for the seven list actions and `send_recipe`, built on the panel's `account_allowed`.
- `diagnostics.py`: `CONF_RELAY_USER` in `TO_REDACT`.
- `media_source.py` (new): photos of running analyses by random ID, held in `hass.data`.
- `pantry_index.py`: choose a fallback entity from the entity states, then call `ai_task.async_generate_data`.
- Tests: the photo tests replace stubbed AI Task modules with real entities, so CI also installs `PyTurboJPEG`, which AI Task imports through the camera integration.
