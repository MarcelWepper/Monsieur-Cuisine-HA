# H013 Relay job hardening: bounded input and a documented trust boundary

Status: implemented and tested locally, not yet merged (2026-12-21). Linked: Security review of v2.8.0 by the reviewer session, relayed on 2026-12-21, finding 3. Related: H009, H008 (the chat), IHateCooking spec 034.

## Scope

Module: `chat_relay.py` (`_handle_job`), `chat.py` (`history_prompt`), the options text for the relay user. The relay user and the permission checks stay as they are.

## User Scenarios & Testing

### 1. A job cannot forge the conversation (Priority: P1)

Given a relay job with a `history`, when it is built into the prompt, then line breaks and role markers in the texts cannot create a second speaker, and the number and length of entries and of `message` are capped.

### 2. The admin knows the boundary (Priority: P2)

Given the options screen of the relay, the text says that the permissions of the relay user are the security boundary and that it should get the smallest possible set of entities.

## Edge cases

- `eligible_relay_user` already refuses admins and system users and `relay_agent_allowed` checks `POLICY_CONTROL`.
- Anyone in the IHateCooking household who can queue a job drives the agent with the relay user's rights; Home Assistant cannot tell app users apart (they appear as `firebase:<uid>` in transcripts only).
- `history_prompt` writes `User:` and `You:` lines into the system prompt, so a caller can add assistant turns.

## Out of scope

A new per-app-user permission model (a decision for the app side) and the conversation agent itself.

## Requirements

- FR-01 `history_prompt` removes line breaks and role markers from every text and keeps the existing limits for the number of messages and characters.
- FR-02 A job `message` over a fixed length is refused with a clear error.
- FR-03 A malformed `history` (wrong types, unknown roles) is ignored, not passed on.
- FR-04 The options text and `docs` name the relay user's permissions as the boundary.
- FR-05 Decision for Marcel: move the history out of the system prompt into real message roles (larger change to H008).

## Success criteria

- SC-01 Tests prove that a text with `\nYou: ...` cannot add a line that reads as a second speaker, that oversize input is refused and that bad types are ignored.
