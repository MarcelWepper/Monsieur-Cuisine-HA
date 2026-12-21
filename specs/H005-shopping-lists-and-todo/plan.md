# Plan

List building is pure code in `mcbridge/` (rows from groups, steps, catalogue ingredients, amount arithmetic). `recipe_panel.py` writes to a chosen to-do entity (`COMPACT_LISTS` for Bring!), keeps the ledger in the store and reads the result back. `todo.py` shows the cloud shopping list. `shopping_sync.py` keeps the household shopping list and a chosen Home Assistant to-do list (Bring! and others) in two-way step: whoever changed since the last run wins, and only entries both sides shared are ever removed.

Tests run without a cloud. Bring! article names come from `mcbridge/bring_articles_de.json`.
