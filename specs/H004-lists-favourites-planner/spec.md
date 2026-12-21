# H004 Recipe lists, favourites and weekly planner

Status: shipped; the spec was written after the fact. Linked: docs/WEB-API-BOOKMARKS.md

## Scope

Module: list, favourite and planner parts of `recipe_panel.py`, the planner client in `mcbridge/`, `calendar.py`. Lists and favourites use the companion app's encrypted routes. The planner adds, moves and removes entries on the cloud.

## User Scenarios & Testing

### 1. Sort recipes into lists and favourites (Priority: P1)

Given own and catalogue recipes, when the user adds or removes them in the panel, then lists and favourites change through the app's encrypted routes. Removing from the favourites puts the recipe back into its other lists, and the favourites view leaves out recipes that only sit in other lists.

Independent test: `tests/test_encrypted_bookmarks.py` (FR-01 to FR-03).

### 2. Plan the week (Priority: P1)

Given a recipe, when the user picks a day, then the planner entry is created, moved or removed. Days outside today minus 7 days to plus 400 days are refused. The calendar shows the entries with a title fallback and skips invalid rows.

Independent test: `tests/test_client_planner.py`, `tests_ha/test_planner.py`, `tests/test_plan_list_roundtrip.py`, `tests/test_account.py` (FR-05 to FR-07).

## Edge cases

- A route the cloud refuses is not asked again for ten minutes (FR-04).
- The planner keeps the local day across daylight saving time and chunk boundaries (FR-06).
- `get_weekly_planner` lists today up to, not including, today + 30 days. A later entry exists in the cloud and the calendar but has no visible entry id until the window reaches it (tasks.md).

## Out of scope

Shopping (H005).

## Requirements

- FR-01 Lists and favourites work through the encrypted app routes: create, rename, delete, list contents, add, remove, favourites and memberships.
- FR-02 Removing from the favourites uses `forceDelete` and re-adds the recipe's other lists right after.
- FR-03 The favourites list leaves out recipes of other lists.
- FR-04 Favourites a route refuses are not requested again for ten minutes.
- FR-05 Planner add, move and remove build the documented request bodies. Days outside today minus 7 days to plus 400 days are rejected.
- FR-06 The planner round trip keeps the local day across daylight saving and chunk boundaries and matches open and ticked rows after a refresh.
- FR-07 Planner entries appear as calendar events with a title fallback. Invalid rows are skipped.

## Success criteria

- SC-01 Request bodies and day-window rejection are shown without a live cloud (FR-05).
- SC-02 Planner add, move and remove work live on `mc-api` (verified on 2026-12-21, see tasks.md).
