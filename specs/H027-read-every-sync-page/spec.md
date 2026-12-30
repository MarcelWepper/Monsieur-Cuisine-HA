# H027 Read every page of an IHateCooking sync

Status: planned for 2.11.1. Linked: H009 (relay and sync). The contract is IHateCooking's `packages/shared/src/haSyncContract.ts` (DL-04).

## Scope

`haSyncDelta` answers with at most 200 entries per collection (100 lists). When more has changed, it sets `pull.hasMore` and gives a `pull.cursor` for the next page. The integration ignored both, yet stored the new sync time. Everything after the first page was therefore never fetched. Reproduced on 2.11.0 on 2026-12-30: of 250 changed recipes 200 arrived.

## User Scenarios & Testing

### 1. A large household arrives completely (Priority: P1)

Given 450 changed recipes in the app, when Home Assistant syncs, then all 450 arrive, and lists contain their recipes even if those come on a later page.

### 2. Entries missed earlier arrive after the update (Priority: P1)

Given a household that synced with 2.11.0 or older, when it syncs for the first time after the update, then missing entries are added and entries that exist here stay as they are.

## Edge cases

- A page fails: nothing is applied and the sync time stays, so the next sync starts over.
- The server announces more data but gives no cursor, repeats one, or never ends: the sync stops with an error.
- A server without pages (no `hasMore`): one request, as before.

## Out of scope

- No change to the interface or to IHateCooking. The backend has offered these fields already.
- A list that was edited here while recipes were missing has already been sent without them. That cannot be told apart from a wanted removal.

## Requirements

- FR-01 While `pull.hasMore` is true, the integration requests the next page with the same `sinceMs` and the received `cursor`, without `push`.
- FR-02 All pages are applied together. The sync time is stored only after the last page arrived.
- FR-03 A missing or repeated cursor, a page without data and more than 200 follow-up pages end the sync with an error.
- FR-04 The first sync of a store written before this change reads everything once. It adds what is missing, keeps recipes, planner entries, shopping items and notes of the same or a newer age, and takes over lists of the same age, whose recipes may have been dropped.

## Success criteria

- SC-01 The tests for FR-01 to FR-04 fail without the change and pass with it.
- SC-02 The requests pass through IHateCooking's own `executeHaSyncDelta` and all entries arrive.
