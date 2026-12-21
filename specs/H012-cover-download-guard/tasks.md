# Tasks H012

## Evidence

- [x] FR-01 `tests_ha/test_cover_download_guard.py` (private, loopback, link-local and mapped addresses refused).
- [x] FR-02 `tests_ha/test_cover_download_guard.py` (redirects to `127.0.0.1` and `10.x` refused before following).
- [x] FR-03 `tests_ha/test_cover_download_guard.py` (oversize, endless redirects); one shared fetch function `fetch_public_bytes`.
- [x] FR-04 H003 FR-04 amended in this change: the URL must be public; local files only through `image_path`.
- [x] FR-05 `tests_ha/test_cover_download_guard.py` asserts the error key; `tests_ha/test_cover_service.py` adapted.

## Files

- custom_components/monsieur_cuisine_cloud/recipe_services.py
- custom_components/monsieur_cuisine_cloud/recipe_fetch.py
- tests_ha/test_cover_download_guard.py
- tests_ha/test_cov_ha_gaps.py
- tests_ha/test_cov_ha_deep.py
- tests_ha/test_cover_service.py
