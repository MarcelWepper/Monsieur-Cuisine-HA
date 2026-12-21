# H017 Documentation matches the current behaviour

Status: draft. Linked: H003, H004, H005, H012 (the behaviour described).

## Scope

User texts (README, `docs/`, action descriptions), `AGENTS.md`, the recipe skill and the bug report form. No change in behaviour.

## User Scenarios & Testing

### 1. A user follows the guide (Priority: P1)

Given the README, a setup guide or an action description, when the user follows it, then it names what the integration does today, in English and German.

### 2. An agent follows AGENTS.md or the skill (Priority: P2)

Given these instructions, when an agent works from them, then they contain no superseded facts.

## Out of scope

The wording of the older specs, code comments and CI. They follow in their own changes.

## Requirements

- FR-01 `image_url` of `set_recipe_cover` is described as public addresses only (H012).
- FR-02 The guides in both languages describe the planner as editable, the browser helper as optional, the two-minute account interval and private saving in Home Assistant.
- FR-03 The README describes the local kitchen without a Lidl account and names the sync menu as it is shown.
- FR-04 `AGENTS.md` and the recipe skill describe generated covers without a title, the live checks of 2026-12-21, the Bot tab and the release through a pull request.

## Success criteria

- SC-01 `tests/test_documentation.py` fails when one of the superseded statements returns.
