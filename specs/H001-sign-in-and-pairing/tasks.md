# H001 tasks

Mapping is by test name. [x] means a test with a matching name exists and its body was not yet read in full. [ ] means no test shown.

- [x] FR-01 `tests/test_authorize_url.py` (all tests)
- [x] FR-02 `tests/test_paste.py`, `tests_ha/test_config_flow.py::test_an_unreadable_state_in_the_paste_is_refused`, `test_the_browser_helper_hands_the_code_back`
- [x] FR-03 `tests/test_redeem_once.py`
- [x] FR-04 `tests/test_callback_flow.py`
- [x] FR-05 `tests_ha/test_config_flow.py::test_the_second_sign_in_of_an_account_is_refused`, `test_reauth_refreshes_the_same_account_only`, `tests/test_reauth.py`
- [x] FR-06 `tests/test_jwt_refresh.py`
- [x] FR-07 `tests/test_smart_requests.py`
- [x] FR-08 `tests_ha/test_init.py::test_unpaired_smart_gets_a_repair_notice`
- [x] FR-09 new `tests_ha/test_config_flow.py::test_the_sign_in_state_token_has_sixteen_random_bytes` (2026-12-21, passes).

## Test bodies read

2026-12-21, assertions read: `tests/test_redeem_once.py` (one redeem with concurrent drivers, one entry after two finishes, no retry after a failure), `tests/test_smart_requests.py` (pairing binds only the two identities, only the current request completes, rejection note repeats no credential), `tests/test_jwt_refresh.py` (401 is `McAuthError`, 503 is `McApiError` and not a reauth), `tests/test_authorize_url.py` (fixed redirect URI, S256 PKCE, nonce, prompt). Not read in full: `tests/test_callback_flow.py`, `tests/test_reauth.py`, `tests/test_paste.py`.

## Open gaps

- [ ] QR decoding in `www/pairing.js` (iPhone, `min(G, B)` extraction, multi-scale) has no automated test: it needs a photo of the Smart's moiré display, and no QR encoder is available here to fake one. Marcel verified it live on 2026-12-10.
- [x] Test names in `tests/` are English since 2026-12-21.
- [x] Assertions of `tests/test_smart_requests.py` and `tests/test_callback_flow.py` read in full on 2026-12-21: pairing binds two identities to the displayed challenge, only the current request completes, replies are recorded, favourites use the encrypted route and are not retried for ten minutes, the sign-in callback drives or leaves the flow, rejects a foreign state token and an incomplete call, and answers in the account's language with `no-store`.

## Files

- tests/test_authorize_url.py
- tests/test_paste.py
- tests/test_redeem_once.py
- tests/test_callback_flow.py
- tests/test_reauth.py
- tests/test_jwt_refresh.py
- tests/test_smart_requests.py
- tests_ha/test_config_flow.py
- custom_components/monsieur_cuisine_cloud/config_flow.py
- custom_components/monsieur_cuisine_cloud/paste.py
- custom_components/monsieur_cuisine_cloud/smart_setup.py
