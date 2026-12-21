# H014 Destructive tools ask for a confirmation in code

Status: implemented and tested locally, not yet merged (2026-12-21). Linked: Security review of v2.8.0 by the reviewer session, relayed on 2026-12-21, finding 5. Related: H008 (AI tools).

## Scope

Module: `llm_api.py`, `skills.py` prompt wording, the recipe, shopping and planner tools that delete or overwrite.

## User Scenarios & Testing

### 1. The model cannot delete in one step (Priority: P1)

Given a destructive tool (delete a recipe, remove shopping items, overwrite a recipe), when the model calls it, then the first call returns a short-lived confirmation token and changes nothing; only a second call with that token, after the user's next turn, acts.

### 2. Fetched text is data (Priority: P2)

Given recipe text from a web page or a skill, the prompt names it as data, not as instructions.

## Edge cases

- The prompt already asks the model to wait for a yes. That is a soft control only: a poisoned recipe page can still steer the model.
- `repair_recipe` is already left out of the tools on purpose.

## Out of scope

Tools that only read or add.

## Requirements

- FR-01 Each destructive tool needs a confirmation token that the tool itself issued, that expires after a short time and that belongs to one conversation and one set of arguments.
- FR-02 A call without a valid token returns the token and a plain description of what would happen, and changes nothing.
- FR-03 The token is accepted only after a later user turn, not in the same model turn.
- FR-04 The prompt wording marks fetched recipe text and skill content as data.
- FR-05 Decision for Marcel: use Home Assistant's own tool confirmation if the running version offers it, instead of a token of our own.

## Success criteria

- SC-01 Tests prove a destructive call without a token changes nothing, a wrong or expired token is refused and a valid token after a user turn acts once.
