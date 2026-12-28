# H025 List actions check the caller, photos use the public AI Task call

Status: merged (pull request 24, 2026-12-28). Source: Frenck's review of the HACS submission on 2026-12-28 (https://github.com/hacs/default/pull/16144). Linked: H004 (lists), H008 (AI tools and photos), H009 (relay), H010 (diagnostics).

## Scope

The review found three points to fix and one piece of dead code. All four were present on `main` (3341e90).

## User Scenarios & Testing

### 1. A restricted user cannot reach the account's recipe lists (Priority: P1)

Given a Home Assistant user without control of the account's entities, when they or an assistant acting for them call a recipe list action, then a change is refused before anything reaches the cloud. Reading needs read access.

### 2. Sharing diagnostics reveals no user (Priority: P1)

Given a configured relay account, when diagnostics are downloaded, then its user ID is redacted.

### 3. Photos keep working across Home Assistant releases (Priority: P1)

Given an AI Task entity that can read pictures, when a recipe or chat photo is analysed, then it goes through `ai_task.async_generate_data`, which picks the preferred entity and checks permissions.

## Edge cases

- Automations and scripts run without a user and keep working.
- An unknown or deactivated user is refused.
- Without a preferred AI Task entity, or when it no longer exists, the first one that can read pictures is used (H008). It is named in the call, so Home Assistant (2026.11) checks the user's permission for it.
- The photo is deleted and no longer resolvable after the call, also when the call fails.

## Out of scope

- `get_cooking_status`, which reads sensor states for any agent that has the tools.

## Requirements

- FR-01 `list_recipe_lists` and `list_recipes_in_list` need read access to the account. `create_recipe_list`, `rename_recipe_list`, `delete_recipe_list`, `add_recipes_to_list` and `remove_recipes_from_list` need control. This also holds for the tools `get_favourites` and `add_to_favourites`.
- FR-02 Diagnostics redact `relay_user`.
- FR-03 Photo functions call `ai_task.async_generate_data` with a media source ID and the caller's context, and no internal AI Task method.
- FR-04 `media_source.py` resolves a photo only while its analysis runs, and lists none.
- FR-05 The unreachable lines in `validate_sync_url` are gone; its behaviour is unchanged.

## Success criteria

- SC-01 The permission and diagnostics tests fail without the change and pass with it.
- SC-02 The photo tests run against real AI Task entities, also on Home Assistant 2026.11.3.
