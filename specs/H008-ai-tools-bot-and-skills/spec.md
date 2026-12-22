# H008 AI tools, cooking bot and skills

Status: shipped; the spec was written after the fact. Linked: IHateCooking specs 004-chat and 034-qwen-chat (app side, out of scope here).

## Scope

Module: `llm_api.py`, `chat.py`, `skills.py`, `pantry_index.py`, the Bot tab in `www/recipes.js`. An `llm.API` per account offers recipe, list and planner tools to conversation agents. Chats are kept per user. Skills are stored and offered as tool.

## User Scenarios & Testing

### 1. A voice or chat agent uses the recipe tools (Priority: P1)

Given the option `ai_tools` is on, when an agent picks the integration's API, then it can search and read recipes, save one from `recipe_json`, add to the shopping list and open a recipe on the Smart. `repair_recipe` is not offered. Turning the option off withdraws the tools.

Independent test: `tests_ha/test_llm_api.py`, `tests_ha/test_cov_llm_chat_http_misc.py::test_all_llm_tools_invocation` (FR-01, FR-04, FR-07).

### 2. The household limits what the agent may do (Priority: P1)

Given access level read, shopping or full and the house rules, when the API is built, then the tool set and the prompt follow them.

Independent test: `tests_ha/test_llm_api.py::test_access_level_and_house_rules` (FR-02, FR-03).

### 3. Talk to the cooking bot (Priority: P2)

Given a user, when they chat in the Bot tab, then each chat keeps its own history, skills can be stored and offered as a tool, and a chat without a user is refused.

Independent test: `tests_ha/test_chat.py`, `tests_ha/test_skills.py`, `tests/chat_tab_browser.cjs` (FR-05, FR-06).

## Edge cases

- Gemini turns free-form object parameters into a `json` string, so `save_recipe` takes text (AGENTS.md).
- A chat older than 4 minutes is sent with the last 20 messages as extra system prompt (AGENTS.md; not mapped to a test).
- A chat whose agent no longer exists continues with the configured agent (FR-08).
- The app chat and its model choice belong to the IHateCooking app (spec 034), not here.

## Out of scope

The IHateCooking app chat and its model choice (spec 034, app side). The relay as transport (H009).

## Requirements

- FR-01 An `llm.API` per account is registered while the `ai_tools` option is on and withdrawn when it is off. Agents can pick the recipe tools.
- FR-02 The access level (read, shopping, full) decides which tools exist. House rules are appended to the prompt.
- FR-03 The default shopping list is an option.
- FR-04 `repair_recipe` is not a tool. `save_recipe` takes `recipe_json` as text.
- FR-05 Chats are separate and keep their history. A chat needs a user. The Firebase chat reuses a stable chat.
- FR-06 Skills are stored and offered as a tool. Panel skill commands check permissions.
- FR-07 Every tool call runs an existing action with the caller's context.
- FR-08 The Bot tab always shows the agent that answers, and it can be changed within a chat. An existing chat keeps its agent; a new chat starts with the configured agent.
- FR-09 When the connection to Home Assistant is lost, the panel names that as the cause.

## Success criteria

- SC-01 Tool registration, levels and chat separation hold in the harness (FR-01 to FR-03, FR-05).
- SC-02 Cooking-bot changes also need `tests/chat_tab_browser.cjs` and live checks of `conversation.koch` and `ai_task.google_ai_task` (AGENTS.md).

## Boundary with Wiener

The standalone Home Assistant bot retains its own conversations and skills. IHateCooking owns Wiener’s recipe context, personal preferences, cooking attempts and saved variants (IHC specs 043–046). The existing Firebase conversational relay can process an app chat, so restricting the IHC route to machine requests requires a separate routing change and acceptance test.
