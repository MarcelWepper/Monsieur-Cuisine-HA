# H001 Lidl sign-in, account lifecycle and Smart pairing

Status: shipped; the spec was written after the fact. Linked: IHateCooking spec 003-distribution; HACS spec 027.

## Scope

Module: `config_flow.py`, `paste.py`, `pairing_issue.py`, `smart_setup.py`, `mcbridge/` sign-in and pairing code, the browser helper. The user signs in at Lidl, the integration redeems the one-time code once, creates one entry per account, refreshes it on reauth and pairs the Smart.

## User Scenarios & Testing

### 1. A user signs in and gets one entry (Priority: P1)

Given the user opens the dialog and picks a region, when they sign in at Lidl with the browser helper or paste the address from the developer tools, then the integration redeems the one-time code once, creates one entry for the account and shows the Smart. The same account cannot be added twice.

Independent test: `tests/test_callback_flow.py`, `tests/test_redeem_once.py`, `tests_ha/test_config_flow.py` (FR-02 to FR-05).

### 2. A session expires and the user signs in again (Priority: P1)

Given a refresh of the token is refused, when Home Assistant asks for reauthentication, then the user signs in again and the same entry is refreshed. A different account aborts. A plain outage during refresh does not ask for sign-in.

Independent test: `tests/test_jwt_refresh.py`, `tests/test_reauth.py` (FR-05, FR-06).

### 3. The user pairs the Smart by QR code (Priority: P1)

Given an unpaired Smart, when the user scans its displayed challenge, then pairing binds only the companion and the Smart to that challenge. A refused request explains the reason without repeating a credential. Until paired, a repair notice stays visible.

Independent test: `tests/test_smart_requests.py`, `tests_ha/test_init.py` (FR-07, FR-08).

## Edge cases

- The state token carries 16 random bytes and lives only in the flow (FR-09).
- A second driver of the same code does not redeem it again (FR-03).
- Never automate the password or the captcha (constitution III).

## Out of scope

Waking a sleeping Smart (H007). Password and captcha are never automated. The code can reach the integration only through the browser helper or a pasted address (AGENTS.md, 2026-12-10).

## Requirements

- FR-01 The authorize URL keeps the app redirect address unchanged, carries PKCE and a state, and sets country and language for the chosen region.
- FR-02 The one-time code arrives through the browser helper or a pasted address. The paste reader accepts a full address, a Chrome console line, a Location header line, the bare code and a URL-encoded state, and rejects unrelated text or an unreadable state.
- FR-03 The code is redeemed exactly once, even with concurrent drivers. Finishing twice creates one entry. A failed redemption is remembered and not repeated.
- FR-04 The callback flow drives the config flow to an entry, rejects a foreign token and reports an abort honestly. The dialog has priority over the callback.
- FR-05 The same account cannot be added twice. Reauth refreshes the existing entry and aborts for a different account.
- FR-06 A refused token refresh starts reauth. An outage during refresh does not.
- FR-07 Pairing binds exactly the two identities to the displayed challenge. Only the current request can be completed. A refusal reason is short and never repeats a credential.
- FR-08 A Smart that is not paired gets a repair notice.
- FR-09 The Lidl sign-in state token uses 16 random bytes.

## Success criteria

- SC-01 A new account signs in, is created once and reauth keeps the same entry (FR-03 to FR-05), shown in `tests_ha/test_config_flow.py` and `tests/test_*`.
- SC-02 No test or log exposes the code, a token or QR secret (FR-07, constitution III). Diagnostics are covered by H010.
