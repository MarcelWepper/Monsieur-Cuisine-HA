# H032 Setup and settings are tested by clicking and saving

Status: planned for 2.11.1.

## Scope

Marcel asked on 2026-12-30 whether the browser tests really click. The panel's did; the setup and settings dialogs were only opened, and accounts and the app were connected through the API. He agreed to test setup, connecting the app and all settings by clicks, with a check that they were saved. Faults found on the way are fixed here. The interface to IHateCooking keeps its fields and routes.

## User Scenarios & Testing

### 1. Every setting is saved (Priority: P1)

Given a real Home Assistant, when a person fills in a form and saves it, then the form shows the same values when it is opened again, and the setting does what it says.

### 2. Connecting the app by hand (Priority: P1)

Given a wrong address or key, when the form is sent, then it stays open, keeps the input and says what is wrong. Given the right pair, the household gets every recipe.

### 3. Signing in again (Priority: P2)

Given an expired Lidl session, when the person signs in again or changes the language, then all settings and the Smart's pairing are kept.

## Edge cases

- The household is not the one that was connected before: it still gets everything.
- The key is well-formed, but IHateCooking refuses it, or cannot be reached.
- The same account is added twice; another Lidl account signs in again.
- A plug without a power meter; a QR code that is unreadable, expired or of another Smart.

## Out of scope

- Lidl's own sign-in page, the browser helper and reading a QR code from a photo.
- The staples option on the Lidl list: the Lidl cloud adds whole recipes.

## Requirements

- FR-01 A runner sets up accounts and the app and fills in every settings form by clicks only, in German on a phone and in English on a computer, and checks what was saved. CI runs it.
- FR-02 The fields under Advanced have their names in both languages.
- FR-03 A mistake in the sync form shows above the form, which stays unfolded and keeps the input. A stored key is never shown.
- FR-04 A sync that was asked for and fails is shown, and a refused new connection is not saved. Without asking for a sync, the pair is saved as before.
- FR-05 A new connection sends everything to the household, with or without an immediate sync.
- FR-06 Before the first sync the form says so in the person's language and names the next step.
- FR-07 An expired Lidl session leads to a message when syncing or pairing.
- FR-08 A Local Kitchen's own list leaves out staples when the option is on.

## Success criteria

- SC-01 The runner passes in both rounds with no browser error and no request outside the simulated contracts.
- SC-02 The full test suite passes.
