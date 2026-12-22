# Plan

Add `add_shopping_recipe` and `clear_shopping_list` to `LocalMcClient`, with the same signatures as `McClient`. Item ids are `ha-r<recipe>-<row>`, so the store's existing upsert prevents duplicates. Deleting uses the store's existing soft delete, which the sync already sends.
