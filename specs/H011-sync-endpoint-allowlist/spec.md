# H011 Sync endpoint allowlist: the connector token goes only to the known host

Status: merged in pull request 9 and released in 2.9.0 (2026-12-21). Linked: Security review of v2.8.0 by the reviewer session, relayed on 2026-12-21, finding 2. Related: H009 (Firebase sync and relay), IHateCooking spec 027 (token rotation).

## Scope

Module: `firebase_sync.py` (`validate_sync_url`), `chat_relay.py` (`relay_url_from_sync_url`), `connect.py`, `smart_setup.py` and the options form in `config_flow.py`. Only the check of the endpoint address.

## User Scenarios & Testing

### 1. A wrong or pasted address cannot leak the token (Priority: P1)

Given an admin pastes or types a sync address, when the host is not the project host or a Cloud Functions host, then the address is refused before any request carries the Bearer token.

### 2. The emulator still works (Priority: P2)

Given a local emulator on `localhost` or `127.0.0.1`, plain http is still accepted for testing.

## Edge cases

- Today `validate_sync_url` accepts every https address and `relay_url_from_sync_url` only checks that the path ends in `/haSyncDelta`.
- Cloud Run style hosts (`*.run.app`) would be refused. Marcel decides whether any other host is needed (FR-05).

## Out of scope

Rotating the connector token (IHateCooking spec 027) and the relay behaviour itself (H009).

## Requirements

- FR-01 `validate_sync_url` accepts https only for the host of `DEFAULT_SYNC_URL` and for hosts that end in `.cloudfunctions.net`; http only for `localhost` and `127.0.0.1`.
- FR-02 `relay_url_from_sync_url` applies the same host rule before it builds the relay address.
- FR-03 The setup in `connect.py`, the Smart setup in `smart_setup.py` and the options form use the same check; a refused address is reported to the user and nothing is sent.
- FR-04 No request that carries the connector token goes to an address that failed the check, including a stored option that was valid before this change (it falls back to the default address and a repair notice says so).
- FR-05 Decision for Marcel: allow further hosts through an explicit list, or keep this fixed rule.

## Success criteria

- SC-01 Tests prove that a foreign https host, a LAN address and a look-alike host such as `host.cloudfunctions.net.evil.example` are refused and that the project host and the emulator pass.
- SC-02 No token value appears in a test, log or spec (constitution III).
