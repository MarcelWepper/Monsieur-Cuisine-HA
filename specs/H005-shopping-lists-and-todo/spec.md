# H005 Shopping lists and Home Assistant to-do

Status: shipped; the spec was written after the fact. Linked: IHateCooking spec 009-ha-devices (shopping on the app side).

## Scope

Module: `shopping_sync.py`, `todo.py`, list building in `recipe_panel.py` and `mcbridge/` local-list code. Recipe ingredients become shopping items in a Home Assistant to-do list or a Bring! list. The local to-do entity holds the list.

## User Scenarios & Testing

### 1. Put a recipe's ingredients on the shopping list (Priority: P1)

Given one or more recipes and a number of servings, when the user copies the ingredients to a Home Assistant to-do list, then equal ingredients add up, a recipe counts once, grams and kilograms merge and amounts scale. Staples stay out unless requested. Repeating the copy keeps quantity and identity.

Independent test: `tests/test_local_list.py`, `tests/test_shopping_copy.py` (FR-01, FR-02).

### 2. Use a Bring! list (Priority: P2)

Given a Bring! list as target, when the plan is copied, then plain names go in, the count is kept outside the list, known articles land in supermarket sections and what was typed by hand stays.

Independent test: `tests/test_local_list.py::test_compact_plan_*` (FR-03).

### 3. Tick items from Home Assistant (Priority: P2)

Given the shopping list entity, when the user ticks or deletes an item, then the entity updates the matching entry and refuses an unknown or renamed one.

Independent test: `tests_ha/test_cov_init_coord_entities.py::test_coordinator_live_sensors_todo_calendar_and_wake` (FR-05).

## Edge cases

- Own recipes are refused by the cloud's shopping route. The panel does not offer them there (AGENTS.md, 2026-12-11).
- A missing or colliding source id is reported instead of copied (FR-02).

## Out of scope

Adding recipes to the Lidl shopping list (own recipes are refused by the cloud; AGENTS.md), Firebase shopping sync (H009).

## Requirements

- FR-01 Equal ingredients add up and a recipe counts once. Grams and kilograms add up and read in kilograms for large sums. Amounts without a number stay apart. Amounts scale with the servings.
- FR-02 A repeated copy keeps quantity and identity. Ticks are scoped to the selected list. A missing or colliding source id is reported. A renamed item keeps its name until the quantity changes. Staples stay out unless requested.
- FR-03 For Bring! lists the plan uses plain names, keeps the count outside the list, keeps what was typed by hand and puts known articles into supermarket sections.
- FR-04 Shopping rows from the account sort by category and order, join text and handle empty or missing lists.
- FR-05 The to-do entity exposes the shopping list.
- FR-06 A free item (name, optional amount) can be added to the shopping list through the to-do entity (`todo.add_item`), then ticked and deleted. The add call is `POST api/v1/users/shoppingList/customItems` with `{name, amount}`; a failed write is reported as `shopping_write_failed` and the list is refreshed.

## Success criteria

- SC-01 List content for given recipes and servings is deterministic and tested without a cloud (FR-01 to FR-03).
