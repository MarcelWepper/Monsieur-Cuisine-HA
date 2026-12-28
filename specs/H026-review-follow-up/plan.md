# Plan

- `llm_api.py`: check the caller on the entity whose state the tool reads.
- `pantry_index.py`: call `ai_task.async_generate_data` without an entity first. The error keys `no_entity` and `entity_not_found` (Home Assistant 2026.11, the minimum in `hacs.json`) lead to a second call with a named entity.
- `diagnostics.py`: one more key in `TO_REDACT`.
- The test harness brings Home Assistant 2026.10 without these keys, so the entity choice is tested in `tests/ha_runtime_smoke.py`.
- Further permission checks reuse `account_allowed`. For a user without access the AI prompt leaves out the household's details, and `load_skill` is not offered.
