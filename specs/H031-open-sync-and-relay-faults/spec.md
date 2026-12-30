# H031 One odd recipe, text or account no longer holds up the others

Status: planned for 2.11.1.

## Scope

The faults that the search of 2026-12-30 found and H028 left open, two known gaps from the interface description, and the collision that IHateCooking's spec 127 would cause. Marcel asked for all of them to be fixed (2026-12-30). The interface to IHateCooking keeps its fields and routes.

## User Scenarios & Testing

### 1. Sending a new recipe to the Smart (Priority: P1)

Given several app recipes that are not in the Lidl account yet, when someone sends one of them to the Smart, then this one is written first and the app gets its number.

### 2. The sync goes on (Priority: P1)

Given an empty draft in the Lidl account, a recipe the cloud refuses or a very long text with emoji, when the sync runs, then everything else still arrives.

### 3. The app's own Smart (Priority: P2)

Given two accounts in Home Assistant, when the Smart of one cooks, then only the app connected to this account shows it.

## Edge cases

- A scheduled refresh is running when the app asks for a recipe: the request waits for it instead of giving up.
- The requested recipe is pausing after failed tries: it is tried at once.
- An app change waits while the export pauses: the account's older version does not replace it.
- A planner entry loses its recipe in the app: it leaves Home Assistant's planner and stays in the app.

## Out of scope

- Renames between the household's list and a linked to-do list (IHateCooking spec 128).
- Proof on a real Smart that the service's retries are long enough.

## Requirements

- FR-01 A recipe requested by the app is exported first, alone and without a pause.
- FR-02 Empty or unreadable recipes in the account are skipped for an hour, or until they change.
- FR-03 After three failed exports a recipe is tried again after 1, 2, 4, 8, 16 and then every 24 hours.
- FR-04 Texts sent to IHateCooking are cut in UTF-16 units, as its limits count.
- FR-05 A sync that IHateCooking refuses as invalid is logged as a warning, once until a sync succeeds.
- FR-06 The relay reports only the cooking state of the account it belongs to.
- FR-07 The service's `open-recipe` connects the Smart first and repeats a refused request up to four times.
- FR-08 A planner entry without a recipe is not taken over, and one that lost its recipe is removed here only.

## Success criteria

- SC-01 The new tests pass and fail against the code before this change.
- SC-02 The full test suite passes.
