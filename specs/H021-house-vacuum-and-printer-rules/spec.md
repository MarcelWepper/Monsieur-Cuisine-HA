# H021 The vacuum robot shows its state in IHateCooking, and printers stay display only

Status: in progress (branch `claude/house-vacuum-ha`). Linked: IHateCooking spec 062 part 2 (rooms in the house, pull requests 37 and 41 on IHateCooking `main`), docs/08-INTEGRATIONS.md section 1.

## Scope

IHateCooking's rooms show shared Home Assistant devices. The vacuum robot is the first device. Home Assistant must send its state (including "docked") and carry out `start`, `pause` and `return` only when the app asks for it. 3D printers must never be switched, not even their chamber lamp, on either side.

## User Scenarios & Testing

### 1. See that the vacuum is docked (Priority: P1)

Given a shared vacuum that reports "docked", when the device list is built, then its readings say docked and not running.

### 2. Trust the state only when HA knows it (Priority: P1)

Given a vacuum in "idle", then docked is left out (unknown), not guessed. Given "cleaning", "returning" or "paused", docked is false.

### 3. Printers are never switched (Priority: P1)

Given a printer's chamber lamp (a light) or a printer plug on the allowlist, when the app asks to switch it, then the request is refused as not switchable.

## Requirements

- FR-01 A vacuum in HA state "docked" sends `docked: true` and `running: false`.
- FR-02 A vacuum in "cleaning", "returning" or "paused" sends `docked: false`. A vacuum in "idle" or "error" sends no `docked` value.
- FR-03 Any entity whose entity id or friendly name matches printer words (drucker, printer, bambu, prusa, creality, anycubic) is refused as `not_switchable` for every action, including lights.
- FR-04 Existing refusals stay as they are (locks, heating, allowlist, action per domain).

## Out of scope

- Solar and printer values (yield, battery, house consumption, print progress, file name). They need the device assignment design, because the integration must know which entity is which.
- Releases, version tags, installation and restarts in Home Assistant. Those are Marcel's steps.

## Success criteria

- SC-01 All tests in `tests_ha/test_home_devices.py` and `tests_ha/test_device_switch.py` pass.
- SC-02 The unit suite in `tests/` passes unchanged.
