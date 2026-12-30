# H028 The sync with IHateCooking loses no change

Status: planned for 2.11.1. Linked: H009 (relay and sync), H027 (all pages), H020 (local shopping list). The rules of the other side are in IHateCooking's `backend/functions/src/haSync.ts`.

## Scope

A bug hunt on 2026-12-30 found four ways in which the sync lost or mixed up data. All were reproduced with tests:

1. When both sides had changed an entry since the last sync, Home Assistant took the app's newer version for the echo of its own and dropped it.
2. Local numbers start at 1000 in every installation and also named the entries in the shared household. After a new setup, a new recipe replaced an old one, in the app too.
3. A change with an older time was never fetched or sent: the app keeps the time of the change when it sends it later, and changes made here while a sync ran were older than the sync.
4. A note on an app recipe that was copied into the Lidl account was sent under its Lidl number.

## User Scenarios & Testing

### 1. Both sides change the same entry (Priority: P1)

Given an entry changed in Home Assistant and later in the app, when they sync, then both show the app's version. The same holds the other way round and for deletions.

### 2. The integration is set up again (Priority: P1)

Given a household with recipes from an earlier installation, when the integration is set up again and recipes are created before and after connecting, then every recipe exists once on both sides.

### 3. The phone had no network (Priority: P1)

Given an item ticked in the shop without a network, when the phone sends it after Home Assistant has synced, then it is ticked in Home Assistant too.

### 4. Something changes while a sync runs (Priority: P2)

Given a running sync, when someone changes or deletes an entry in Home Assistant, then the next sync sends it.

## Edge cases

- A repeated entry that was deleted here does not come back.
- A repeated entry changes nothing, also when the cloud has priority.
- Recipes that an older version sent under their number keep it.
- A recipe saved in Home Assistant gets the server's time after the sync. It must not be written back to the Lidl account because of that.

## Out of scope

- No change to the fields or to the backend. Ids stay plain text; new entries get longer ones. The app side was told.
- Clocks that are far apart: the newest time wins, as before.
- Changes that the phone sends more than seven days late.
- Damage that has already happened cannot be told apart from wanted changes.

## Requirements

- FR-01 A pulled entry counts as an own echo only if it carries the time under which the server stores the sent entry. Any other entry is compared by age.
- FR-02 New recipes, lists, planner entries and shopping items get a random shared id. A local number is used once, and a number that comes from the app is taken over only if it is free here.
- FR-03 Each pull repeats the last hour, and every six hours the last seven days. Entries of the same age, and entries deleted here since, are ignored.
- FR-04 An entry changed or deleted while a sync runs is sent by the next sync. Only one sync runs at a time.
- FR-05 Notes of a linked recipe use the app's recipe id, also when they are saved under its number in the Lidl account.
- FR-06 The server's time on an own echo does not make the recipe's copy in the Lidl account look outdated.

## Success criteria

- SC-01 The tests for FR-01 to FR-06 fail without the change and pass with it.
- SC-02 `tools/sync_ha_playwright.py` passes the four scenarios through the recipe panel of a real Home Assistant at phone size. It runs in CI.
