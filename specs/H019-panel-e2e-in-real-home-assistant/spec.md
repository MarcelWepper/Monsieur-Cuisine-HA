# H019 The recipe panel is tested in a real Home Assistant

Status: merged (pull request 16, 2026-12-22). Linked: H003 (recipes), H004 (lists and planner), H005 (shopping), H008 (bot and skills), H018 (CI on the supported Home Assistant).

## Scope

A CI acceptance that clicks through the recipe panel in a temporary Home Assistant, with a simulated Lidl cloud that accepts only known requests. No change in what the integration does.

## User Scenarios & Testing

### 1. A change breaks a tab (Priority: P1)

Given a pull request that breaks recipes, favourites, shopping, planner or bot, when CI runs, then the acceptance fails at that step.

### 2. A change sends something the cloud does not accept (Priority: P1)

Given a request with another route, header or body than the verified ones, when the panel triggers it, then the acceptance fails and names the request.

## Edge cases

- The service's documented refusals (own recipes in the catalogue and on the shopping list) and an expired session are answered as the real service does.
- `forceDelete` empties every list, as seen live on 2026-12-10, so the test proves that the integration restores the others.
- The instance has no recorder. The runner answers the frontend's `recorder/info`, so every browser error counts.

## Out of scope

- The real Lidl cloud and its sign-in page (Marcel, 2026-12-22: out of scope as long as the API calls are right). The simulated cloud cannot notice that the vendor changed the service.
- The real Firebase backend: a separate task against the test project, run from the IHateCooking repository.
- A real AI model, live cooking status and the physical Smart.

## Requirements

- FR-01 The runner starts the supported Home Assistant with its frontend, sets the account up through the config flow and drives the panel in Chromium at 390 x 844.
- FR-02 It covers: create with picture, publish, edit and delete a recipe; create, rename, fill and delete a list; favourites; shopping list add, tick, copy, remove and clear; planner add, move and remove; bot chat through the integration's AI tools; skills; renewal of an expired session.
- FR-03 The simulated cloud checks route, method, headers, encryption, query and body of each request and records every one outside the known contract. One such request, a browser error or a planned route that was never used fails the run.
- FR-04 The acceptance runs in the required CI job `relay-browser`.

## Success criteria

- SC-01 The acceptance passes locally and in CI.
- SC-02 Deliberate faults in the client and in the panel make it fail.
