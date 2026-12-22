# H008 tasks

Mapping is by test name. [x] means a test with a matching name exists and its body was not yet read in full. [ ] means no test shown.

- [x] FR-01 `tests_ha/test_llm_api.py::test_agents_can_pick_the_recipe_tools`, `test_the_option_withdraws_the_tools`
- [x] FR-02 `tests_ha/test_llm_api.py::test_access_level_and_house_rules`
- [x] FR-03 `tests_ha/test_llm_api.py::test_options_choose_the_shopping_list`
- [x] FR-04 `tests_ha/test_llm_api.py::test_agents_can_pick_the_recipe_tools` (body read: `repair_recipe` is not in the tool names) and `test_llm_api.py` line 56 / `test_cov_llm_chat_http_misc.py` for `save_recipe` with `recipe_json`.
- [x] FR-05 `tests_ha/test_chat.py`
- [x] FR-06 `tests_ha/test_skills.py`
- [x] FR-07 `tests_ha/test_cov_llm_chat_http_misc.py::test_all_llm_tools_invocation` (passes since the planner dates are relative).
- [x] FR-08 `tests/chat_tab_browser.cjs` (agent shown with a configured default, changed within a chat, new chat starts with the configured agent)
- [x] FR-09 `tests/chat_tab_browser.cjs` (both forms of a lost connection, other errors keep their text)

## Test bodies read

2026-12-21, assertions read: `tests_ha/test_llm_api.py` (API id registered and withdrawn, read level has no write tools, shopping level adds list and planner tools, house rules and the chosen list in the prompt), `tests_ha/test_chat.py` (separate chats, history sent as extra system prompt, a chat needs a user, stable Firebase chat id with the detective instructions), `tests_ha/test_skills.py` (list, load tool, admin-only commands raise `Unauthorized`).

## Open gaps

- [x] `tests/chat_tab_browser.cjs` and `tests/pantry_remix_photo_browser.cjs` passed locally on 2026-12-21 and run in the CI job `recipe-panel`. `tests/full_ui_browser.cjs` (5 tabs, 390 px) is now part of that job too and the job passed on pull request 3.
- [x] Photo chat and the `ai_task` fallback are mapped: `tests_ha/test_cov_v2_local_first.py::test_chat_send_with_photo_uses_vision_and_tool_hint` (photo analysed by the vision task, summary and tool hint reach the agent), `tests_ha/test_cov_pantry_and_photo.py::test_photo_recipe_scan_and_error_paths` (no AI Task, no vision support, scan, empty output) and new `test_photo_scan_picks_a_vision_ai_task_when_no_preferred_entity_is_set` (2026-12-21, passes: without a preferred entity the first vision-capable entity is used, never a text-only one; with none, an error).
- [x] Pantry index tests `tests_ha/test_cov_pantry_and_photo.py` are mapped to FR-07: normalisation, `parse_have`, matching with missing items, the cached index, the read-level tool `FindRecipesByIngredients`, and the shopping add.
- [x] The history rule (agent forgets after 240 s, last 20 messages, 6000 characters) is asserted by new `tests_ha/test_chat.py::test_an_agent_that_forgot_a_chat_gets_its_last_twenty_messages_within_the_size_cap` (2026-12-21, passes). The 240 s freshness switch itself is read from `chat.py`; the test covers the constants and the prompt, not the clock.

## Files

- tests_ha/test_llm_api.py
- tests_ha/test_chat.py
- tests_ha/test_skills.py
- tests_ha/test_cov_llm_chat_http_misc.py
- tests_ha/test_cov_pantry_and_photo.py
- tests/chat_tab_browser.cjs
- custom_components/monsieur_cuisine_cloud/www/recipes.js
- custom_components/monsieur_cuisine_cloud/llm_api.py
- custom_components/monsieur_cuisine_cloud/chat.py
- custom_components/monsieur_cuisine_cloud/skills.py
- custom_components/monsieur_cuisine_cloud/pantry_index.py
