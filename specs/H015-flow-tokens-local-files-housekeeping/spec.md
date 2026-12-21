# H015 Flow token lifetime, local secret files and housekeeping

Status: implemented and tested locally, not yet merged (2026-12-21). Linked: Security review of v2.8.0 by the reviewer session, relayed on 2026-12-21, findings 6, 7 and 9.

## Scope

Module: `http.py`, `config_flow.py` (flow token stores), `tools/mc_cli.py`, `tools/grpc_status.py`, `mcbridge/crypto.py` (text only).

## User Scenarios & Testing

### 1. A sign-in token does not live forever (Priority: P2)

Given a flow token or flow start entry, it expires after a short time and is removed when the flow ends or is aborted.

### 2. A local secret file is private (Priority: P2)

Given the helper tool writes the refresh token to a local file, the file is created readable by its owner only.

## Edge cases

- `McStartView` carries the flow id and the token in the query; `Referrer-Policy: no-referrer` is already set and the debug lines log only booleans. Keep both.
- The sign-in code exchange and the AES-CBC without a MAC are dictated by the Tecpal and Lidl protocol; only a comment is possible (FR-04).

## Out of scope

Changing the protocol.

## Requirements

- FR-01 Entries in `DATA_FLOW_TOKENS` and `DATA_FLOW_STARTS` expire after 15 minutes and are removed when the flow finishes or aborts.
- FR-02 `McCallbackView` limits wrong token attempts (simple counter per flow).
- FR-03 `tools/mc_cli.py` creates its secrets file with mode `0o600`; `tools/grpc_status.py` documents the same.
- FR-04 `mcbridge/crypto.py` names the protocol constraint (RSA PKCS1v15, AES-CBC without MAC) in a comment and drops the stale German placeholder line from its docstring.
- FR-05 Tokens never appear in logs (checked for the new code paths).
- FR-06 The guards that the review verified as good stay covered by regression tests: address guard (IPv4-mapped, NAT64, site-local), cover view auth and 24-hex cover id, skill slug and path containment, relay switch allowlist, redacted diagnostics (review finding 10).

## Success criteria

- SC-01 Tests prove that an expired token is refused, an aborted flow leaves no entry and the secrets file has mode 600.
