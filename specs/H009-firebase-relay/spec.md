# H009 Firebase sync, IHateCooking relay and device sharing

Status: shipped; the spec was written after the fact from code, CHANGELOG 2.7.0 and the existing tests. Linked IHateCooking specs: 027-hacs-review (T-045, T-056), 032-spec-ci (T-058), 005-bridge, 009-ha-devices, 019-ha-standalone.

## Scope

Modules: `firebase_sync.py`, `chat_relay.py`, `auto_sync.py`. The integration talks to the IHateCooking Firebase endpoint (`haSyncDelta`, `haChatRelay`) with a connector token saved in Home Assistant. Bring! and Lidl stay in Home Assistant.

## User Scenarios & Testing

### 1. A household connects the app and shares recipes (Priority: P1)

Given an administrator pastes the connector code, when the connection is confirmed, then the integration stores the endpoint and token, reloads and syncs recipes, shopping items and planner entries in both directions. A rejected code keeps the old settings.

Independent test: `tests_ha/test_connect.py`, `tests/test_firebase_sync.py`, `tests_ha/test_firebase_sync.py` (FR-01 to FR-05, FR-15).

### 2. An administrator turns the relay on deliberately (Priority: P1)

Given the relay is off by default, when an administrator selects a conversation agent and a dedicated non-admin account and saves, then polling starts without a restart. If the account becomes an administrator, inactive or loses control of the agent, polling stops and queued jobs fail with "failed" instead of running.

Independent test: `tests_ha/test_chat_relay.py` (FR-06 to FR-10). Isolated real Home Assistant: `tools/real_ha_playwright.py` (spec 027 T006).

### 3. The household shares and switches only chosen devices (Priority: P2)

Given nothing is shared by default, when the user ticks a light, socket, fan, extractor hood or the vacuum robot, then it appears in the app within about 10 seconds. It can be switched only if it is also ticked in the second list. A lock, alarm, door or gate name is refused, heating is never switched on, and disconnecting clears both lists.

Independent test: the connector and relay tests in `tests_ha` (FR-11 to FR-14; device sharing and switching were removed with H023).

## Edge cases

- A sync that fails (HTTP 500, invalid JSON, network error, wrong response shape, HTTP 401 or 403) raises a sync error, keeps local data and keeps the last sync time (FR-05).
- A deletion made while offline is pushed as a tombstone and cleared only after the push (FR-02).
- Pushes above the batch limit are split (FR-03).

## Out of scope

- Server behaviour of the sync function: idempotent duplicate pushes, clock skew, paging of pulled changes, concurrent writers and old app versions belong to the IHateCooking backend (decision by Marcel, 2026-12-21). The client side is FR-02 and FR-05.

- Plain text chat with a local model (IHateCooking spec 034-qwen-chat) is a requirement of the app and its backend, not of this integration. Marcel decided on 2026-12-21 that it is not built, measured or tracked here. The relay stays the transport for actions in Home Assistant (open a recipe, switch an allowed device, chat through the selected conversation agent). Which conversation agent the administrator selects is the administrator's choice.

## Requirements

### Sync

- FR-01 Recipes, shopping items and planner entries sync with the connected household through `haSyncDelta`, in both directions.
- FR-02 The newest valid change wins. Deletions are kept as tombstones and an own echo is not applied twice.
- FR-03 Large pushes are split into chunks within the backend batch limits.
- FR-04 The sync URL must be `https` and end in `/haSyncDelta`. Plain `http` is accepted only towards `127.0.0.1` or `localhost`. The connector token is validated and never appears in an error.
- FR-05 A failed or unauthorised sync reports a status and never loses local data.

### Relay

- FR-06 The relay is off by default and needs its own opt-in.
- FR-07 The relay runs only with an explicitly chosen conversation agent and a dedicated, active, non-admin, non-system Home Assistant account. There is no fallback to a default agent.
- FR-08 Chat, recipe-open and switch jobs run with that account's permissions. The account is checked again after each poll. If the account or agent stops being eligible, polling stops.
- FR-09 Saving valid options starts polling without a restart. Disabling stops it. Restart without a selection leaves the relay off.
- FR-10 The relay URL is derived from the sync URL (`haSyncDelta` becomes `haChatRelay`) and follows the same scheme rule as FR-04.

### Devices

- FR-11 Only devices the user ticked under "Geräte mit IHateCooking teilen" are shared (default none). Locks and alarms are never shared. The set is capped and names are trimmed.
- FR-12 A device can be switched from the app only if it is also ticked under "Geräte, die die App schalten darf" (default none).
- FR-13 Names that read as lock, alarm, door or gate are refused. Lights are not affected. Heating is never switched on. The vacuum robot accepts start, pause and return to base.
- FR-14 Disconnect clears the shared devices (the switchable part was removed with H023).
- FR-16 The relay long-polls for up to 25 s, or 4 s while a Smart is cooking, with a request timeout of 35 s. After a failed poll, or while the account or agent is ineligible, it pauses 10 s before trying again. The data sync uses a 30 s request timeout.
- FR-15 Connecting the app needs an administrator. A rejected connection keeps the old settings.

## Success criteria

- SC-01 Each requirement above maps to at least one test (see tasks.md). Gaps are listed there as open.
- SC-02 Relay behaviour is shown on an isolated Home Assistant instance with synthetic data (spec 027 T006, 11 of 11 checks, simulated Firebase, conversation provider and Smart transport).
- SC-03 Production behaviour is not claimed by tests. Production evidence is recorded in the IHateCooking board.

## Boundary with Wiener

For IHateCooking, the integration supplies machine observations, appliance-specific recipe conversion and explicitly requested device actions. Existing household sync and HA history provide data to the app. The IHateCooking app owns interpretation, personal preferences, corrections and saved variants. Personal learning profiles are outside this connector contract.
