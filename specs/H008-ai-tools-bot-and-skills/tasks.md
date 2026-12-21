# H008 tasks

Mapping is by test name. [x] means a test with a matching name exists and its body was not yet read in full. [ ] means no test shown.

- [x] FR-01 `tests_ha/test_llm_api.py::test_agents_can_pick_the_recipe_tools`, `test_the_option_withdraws_the_tools`
- [x] FR-02 `tests_ha/test_llm_api.py::test_access_level_and_house_rules`
- [x] FR-03 `tests_ha/test_llm_api.py::test_options_choose_the_shopping_list`
- [x] FR-04 `tests_ha/test_llm_api.py::test_agents_can_pick_the_recipe_tools` (body read: `repair_recipe` is not in the tool names) and `test_llm_api.py` line 56 / `test_cov_llm_chat_http_misc.py` for `save_recipe` with `recipe_json`.
- [x] FR-05 `tests_ha/test_chat.py`
- [x] FR-06 `tests_ha/test_skills.py`
- [x] FR-07 `tests_ha/test_cov_llm_chat_http_misc.py::test_all_llm_tools_invocation` (passes since the planner dates are relative).

## Test bodies read

2026-12-21, assertions read: `tests_ha/test_llm_api.py` (API id registered and withdrawn, read level has no write tools, shopping level adds list and planner tools, house rules and the chosen list in the prompt), `tests_ha/test_chat.py` (separate chats, history sent as extra system prompt, a chat needs a user, stable Firebase chat id with the detective instructions), `tests_ha/test_skills.py` (list, load tool, admin-only commands raise `Unauthorized`).

## Open gaps

- [ ] Photo chat and the `ai_task` auto-fallback are in AGENTS.md but not mapped to named tests.
- [x] The history rule (agent forgets after 240 s, last 20 messages, 6000 characters) is asserted by new `tests_ha/test_chat.py::test_an_agent_that_forgot_a_chat_gets_its_last_twenty_messages_within_the_size_cap` (2026-12-21, passes). The 240 s freshness switch itself is read from `chat.py`; the test covers the constants and the prompt, not the clock.
- [ ] Pantry index and photo tests (`tests_ha/test_cov_pantry_and_photo.py`) are not mapped to requirements yet.
- [x] `tests/chat_tab_browser.cjs` and `tests/pantry_remix_photo_browser.cjs` passed locally on 2026-12-21 and run in the CI job `recipe-panel`. `tests/full_ui_browser.cjs` (5 tabs, 390 px, Chromium and WebKit) passed locally; CI does not run it.

## Files

- tests_ha/test_llm_api.py
- tests_ha/test_chat.py
- tests_ha/test_skills.py
- tests_ha/test_cov_llm_chat_http_misc.py
- tests_ha/test_cov_pantry_and_photo.py
- tests/chat_tab_browser.cjs
- custom_components/monsieur_cuisine_cloud/llm_api.py
- custom_components/monsieur_cuisine_cloud/chat.py
- custom_components/monsieur_cuisine_cloud/skills.py
- custom_components/monsieur_cuisine_cloud/pantry_index.py
