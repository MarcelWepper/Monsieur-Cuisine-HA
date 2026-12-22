# H022 Home Assistant devices for the house roles

Status: in progress (branch `claude/house-roles-ha`). Linked: IHateCooking spec 063 (house roles, PR 45 merged), IHateCooking PR 42 (haSyncDelta answer, backend part not yet pushed), H021.

## Scope

In IHateCooking the household assigns one device to each house role (solar, printer, vacuum). This integration reads that assignment from the sync answer and sends the values of the assigned device. Values come only from facts (device class, state class, unit), never from names. Where a value is not certain, it is left out.

## User Scenarios & Testing

### 1. The solar role shows yield and battery (Priority: P1)

Given the solar role points to a device with exactly one energy sensor (total increasing) and one battery sensor in %, then the device is sent with yield in kWh and battery in %.

### 2. The printer role shows progress (Priority: P1)

Given the printer role points to a device with exactly one sensor in % (measurement), then the device is sent with progress in %.

### 3. Uncertain values are left out (Priority: P1)

Given two energy sensors on the solar device, or a battery above 100 %, then no yield or battery is sent.

### 4. Only this integration's assignments count (Priority: P2)

Given an assignment from HomeKit, an unknown role or a malformed entity id, then nothing is used for it.

## Requirements

- FR-01 The `houseRoles` field of the haSyncDelta answer is read. An old backend without it changes nothing.
- FR-02 Only `source` `home_assistant` with a valid entity id and a known role is used.
- FR-03 A role device is sent even when it was not ticked, with the kind of its role (solar and printer: other, vacuum: vacuum).
- FR-04 Yield, battery and progress are sent only when exactly one entity matches the fact and the value is in range.
- FR-05 Printers stay display only; no switch is added (H021 rules stay).
- FR-06 Consumption in W and the print file name are not sent: no fact identifies them yet, so they stay "nicht zugeordnet".

## Out of scope

- The inverter switch (never).
- Releases, installation and restarts (Marcel's steps).
- The backend change in IHateCooking PR 42 (tracked there).

## Success criteria

- SC-01 `tests_ha/test_house_roles.py` and `tests_ha/test_home_devices.py` pass.
- SC-02 The unit tests in `tests/` pass unchanged.
