# H003 tasks

Mapping is by test name. [x] means a test with a matching name exists and its body was not yet read in full. [ ] means no test shown.

- [x] FR-01 `tests_ha/test_cov_panel_and_edit.py::test_address_allowed_variants`, `test_public_resolver_and_check_public`, `test_fetch_recipe_page_redirect_ok_and_errors`
- [x] FR-02 `tests/test_translator.py`
- [x] FR-03 `tests/test_cover.py`, `tests_ha/test_init.py::test_send_recipe_private_generates_default_cover`
- [x] FR-04 `tests_ha/test_cover_service.py`
- [x] FR-05 `tests_ha/test_cov_panel_and_edit.py::test_recipe_edit_helpers_and_commands`, `test_panel_commands_end_to_end`
- [x] FR-06 `tests/test_escaped_text.py`
- [x] FR-07 `tests_ha/test_init.py::test_recipe_actions_run_the_panel_commands`, `test_recipe_list_services`
- [x] FR-08 `tests/test_lidl_export.py`, `tests_ha/test_lidl_export_ha.py`
- [x] FR-09 `tests_ha/test_init.py::test_send_recipe_private_generates_default_cover` and `tests_ha/test_cov_init_coord_entities.py::test_init_services_lists_send_open_copy` (body read: open succeeds with `connection == "confirmed"`, and a 401 from the cloud raises `HomeAssistantError`).

## Test bodies read

2026-12-21, assertions read: `tests/test_translator.py` (half speed rounds up with a warning, turbo gives a warning, spoon amounts get their own step, review flags a missing ingredient), `tests/test_cover.py`, `tests_ha/test_cover_service.py` (exact sizes, `Unauthorized`, `cover_path_not_allowed`, cover action keeps `recipe_id`), `tests/test_lidl_export.py` (export once, update never creates twice, gives up at `MAX_FAILURES`, imported titles stay out, one-off import only once), `tests_ha/test_cov_panel_and_edit.py` (private and special addresses refused, `rewrite_would_lose`), `tests/test_escaped_text.py`.

## Open gaps

- [x] Change photo and `rewrite_would_lose` are covered by named tests: `tests_ha/test_cov_panel_and_edit.py` (`rewrite_would_lose` is true for a rewrite that would lose steps or ingredients and false for a stored own recipe, assertions at lines 272-274), `tests_ha/test_cov_ha_deep.py::test_recipe_services_and_panel_error_branches` (`_replace_cover` refuses a missing recipe id, an invalid cover, a rewrite that would lose data, missing times and a cloud error) and `tests_ha/test_cover_service.py` (sizes, path, URL, permissions). Marcel also confirmed it on the phone.
- [x] Assertions of `tests/test_translator.py` and `tests/test_lidl_export.py` read in full on 2026-12-21: the instruction parser (time, speed, temperature, direction, turbo and half speeds with warnings), step splitting with amounts in their own step, ingredient lines, the draft payload, an English recipe to preview and payload, and export once and again only after a change, never a second recipe, give up after the failure limit, imported titles never exported.
- [x] Browser tests `tests/recipe_panel_browser.cjs` and `tests/recipe_ingredients_browser.cjs` passed locally on 2026-12-21 (de and en) and run in the CI job `recipe-panel`.

## Files

- tests/test_translator.py
- tests/test_cover.py
- tests/test_escaped_text.py
- tests/test_lidl_export.py
- tests_ha/test_cover_service.py
- tests_ha/test_cov_panel_and_edit.py
- tests_ha/test_lidl_export_ha.py
- tests_ha/test_init.py
- custom_components/monsieur_cuisine_cloud/recipe_panel.py
- custom_components/monsieur_cuisine_cloud/recipe_edit.py
- custom_components/monsieur_cuisine_cloud/recipe_fetch.py
- custom_components/monsieur_cuisine_cloud/cover_image.py
- custom_components/monsieur_cuisine_cloud/recipe_services.py
- custom_components/monsieur_cuisine_cloud/lidl_export.py
