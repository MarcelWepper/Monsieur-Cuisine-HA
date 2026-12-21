<!-- Sync Impact Report
1.0.0 to 1.1.0. Clarified ownership across IHateCooking and Home Assistant. Existing Constitution Check applies. Affected specs: IHC 034 and 043–046, HA H008 and H009.
-->
# Monsieur Cuisine HA Constitution

## I. Spec first
Every change to the integration, its panels, its tests or its CI belongs to a spec under `specs/`. A spec folder holds `spec.md`, `plan.md`, `tasks.md` and `state.md`. Earlier work without a spec gets one after the fact, written from code, CHANGELOG and tests, with gaps listed as open instead of invented.

## II. Evidence
Each requirement (`FR-NN`) is mapped in `tasks.md` to a named test or to a recorded manual or live check. A checked task means the evidence was read, not that a test with a similar name exists. Unit, `tests_ha`, mypy strict and, for UI changes, the browser tests run on the frozen working tree before a release is proposed. Skips, failures and untested platforms are recorded.

## III. Safety of the home and the account
Never restart Home Assistant, never switch a device and never open a recipe on the Smart without Marcel's yes in chat. Never restart while `sensor.monsieur_cuisine_cooking_state` or `kitchen_status` shows active cooking. Never automate the Lidl password or captcha. No secrets, tokens, QR pairing data, IPs or account data in the repository, in specs, in evidence or in diagnostics. Locks and alarms are never shared or switched. Heating is never switched on.

## IV. Scope and ownership
Work happens on `main` or on a feature branch named after its spec. One spec per branch, one draft pull request per reviewable change. Another person's uncommitted work stays untouched. Pull first and report conflicts. Commits, pushes, tags, releases, installs and live Home Assistant actions need Marcel's yes each time. Public docs, commits and code are English.

## V. Bounded scope with the app
Requirements of the IHateCooking app and its backend are tracked in the IHateCooking repository. This integration tracks only what Home Assistant does: the relay as transport, device sharing, recipe and shopping sync. A spec states what it leaves out.

For IHateCooking, Home Assistant supplies machine observations, appliance-specific recipe conversion, household synchronization and explicitly requested device actions. IHateCooking owns ordinary Wiener chat routing, context selection, personal learning, cooking memories and saved variants. The connector must not require personal learning profiles or ordinary Wiener chat. The standalone Home Assistant bot retains its own local conversations and skills.

## Governance
Marcel approves changes to this constitution. A change to a requirement updates its spec, its task mapping and its test in the same pull request. `scripts/spec-context --check` and `scripts/spec-gate` check structure and paths. They do not replace review of behavior.

**Version** 1.1.0 | **Ratified** 2026-12-21 (Marcel delegated the decision to mc-dev in chat: "Mach du") | **Last amended** 2026-12-21
