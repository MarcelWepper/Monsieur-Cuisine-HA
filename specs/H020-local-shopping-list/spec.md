# H020 The shopping list works in the local kitchen

Status: merged (pull request 17, 2026-12-22). Linked: H005 (shopping lists). Found by the end-to-end run of the IHateCooking repository (its spec 048) on 2026-12-22.

## Scope

In the local kitchen (no Lidl account) `add_to_shopping_list` and `clear_shopping_list` failed with an unexpected error, because `LocalMcClient` lacked both methods. The Lidl account is not affected.

## User Scenarios & Testing

### 1. Shop for a recipe without a Lidl account (Priority: P1)

Given a local recipe with ingredients, when it is added to the shopping list, then each ingredient is on the list with amount and unit.

### 2. Empty the list (Priority: P1)

Given items on the local list, when the list is cleared, then it is empty and the deletions sync to IHateCooking.

## Edge cases

- Adding the same recipe again creates no duplicates and brings back ticked or deleted rows as open.
- A recipe without ingredients is refused with the existing message instead of an unexpected error.

## Out of scope

- Adding up equal ingredients of several recipes.
- A new button for own recipes in the recipe view.

## Requirements

- FR-01 Adding a local recipe puts each of its ingredients on the local list, with name, amount and unit, once per recipe and row.
- FR-02 A recipe without ingredients is refused with `shopping_write_failed`.
- FR-03 Clearing removes every item of the local list and keeps the deletions for the sync.

## Success criteria

- SC-01 Tests through the Home Assistant actions fail without the change and pass with it.
