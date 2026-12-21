# Plan

`llm_api.py` builds one `llm.API` per account and maps each tool to an integration action, with `llm_context.context`. `chat.py` stores chats by user and wraps `conversation.async_converse`. `skills.py` stores skills on disk with a size cap. `pantry_index.py` backs pantry and photo features.

The Cooking Bot is protected (AGENTS.md): any change to these modules needs the chat tests in `tests_ha/`, the 390 px layout test `tests/chat_tab_browser.cjs` and a live check of `conversation.koch` and `ai_task.google_ai_task` before a release.
