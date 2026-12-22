# H003 Recipes: panel, editor, cover, import and Lidl export

Status: shipped; the spec was written after the fact. Linked: IHateCooking spec 006-recipes (app side).

## Scope

Module: `recipe_panel.py`, `recipe_edit.py`, `recipe_fetch.py`, `cover_image.py`, `recipe_services.py`, `lidl_export.py`, `www/recipes.js`, the recipe translator in `mcbridge/`. Browse, edit, import from a link, give a private recipe a cover, open it on the Smart and keep own recipes in step with the Lidl account.

## User Scenarios & Testing

### 1. Bring a web recipe into the kitchen (Priority: P1)

Given a recipe link, when the user pastes it, then the panel shows a preview with the translated machine steps and warnings, and the user saves it as draft or privately. A non-public address is refused.

Independent test: `tests/test_translator.py`, `tests_ha/test_cov_panel_and_edit.py` (FR-01, FR-02).

### 2. Cook it on the Smart (Priority: P1)

Given a private recipe without a cover, when the user saves it, then a generated cover without a title is made in both sizes and the recipe can be opened on the paired Smart. Amounts with spoons appear in their own text step before the programme.

Independent test: `tests/test_cover.py`, `tests_ha/test_init.py`, `tests_ha/test_cov_init_coord_entities.py` (FR-02, FR-03, FR-09).

### 3. Keep own recipes in step with the Lidl account (Priority: P2)

Given an own recipe, when it changes, then it is exported again only after the change, never twice after a failure, and imported titles are not sent back.

Independent test: `tests/test_lidl_export.py`, `tests_ha/test_lidl_export_ha.py` (FR-08).

## Edge cases

- Text typed into the cloud comes back HTML-escaped and is decoded wherever it is read (FR-06).
- The cover action is admin only and reads only allowed paths (FR-04).
- A rewrite that would simplify a recipe is refused (FR-05).

## Out of scope

Lists and planner (H004), shopping (H005), machine steps in the cooking page (H006), the app's own recipe editor.

## Requirements

- FR-01 A web recipe is imported by link into a preview and saved as draft or privately. Link fetching refuses non-public addresses and handles redirects and errors.
- FR-02 The translator turns recipe text into machine programme chains (time, temperature, speed, reverse, turbo, scale), warns where it rounds or cannot, and gives amounts with spoons their own text step before the programme.
- FR-03 A private recipe without a cover gets a generated cover without a title in both sizes (1560x945, 780x473). Own photos stay untouched.
- FR-04 `set_recipe_cover` is admin only, reads an allowed path or a public URL (private and local addresses and redirects to them are refused, H012), crops and resizes to both sizes and keeps list memberships.
- FR-05 The recipe editor reads and saves with a verified round trip and refuses a rewrite that would lose content.
- FR-06 Recipe text from the cloud is unescaped wherever it is read.
- FR-07 Actions for agents run the same panel commands as the panel.
- FR-08 Own recipes are exported to the Lidl account once and again only after a change. A failure never creates a recipe twice and gives up. Imported titles are not exported again. The one-off import takes own recipes over completely and only once, never writes catalogue recipes back.
- FR-09 `send_recipe` with `private: true` plus `open_recipe_on_smart` opens a private recipe on the paired Smart.

## Success criteria

- SC-01 A recipe can be imported, edited, given a cover and exported, shown by the mapped tests and `tests/recipe_panel_browser.cjs` in CI.
- SC-02 No credential, token or QR secret appears in the panel output (constitution III).
