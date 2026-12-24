# Tasks H024

- [x] T1 Service module with the four endpoints and the Bearer guard
- [x] T2 Tests with fakes: guard, missing fields, refresh, no secret in responses or logs
- [x] T3 Local runs: service tests 7 pass, unit suite 373 pass
- [ ] T4 Draft PR, linked to IHateCooking spec 103 and PR 109
- [ ] T5 CI wiring for service/tests (follow-up)

## Files T-H024

- service/smart_service.py
- service/__init__.py
- service/tests/check_smart_service.py
- specs/H024-stateless-smart-service/spec.md
- specs/H024-stateless-smart-service/plan.md
- specs/H024-stateless-smart-service/tasks.md
- specs/H024-stateless-smart-service/state.md

## Requirements covered

- FR-01 (T1, T2): mcbridge imported from the integration folder
- FR-02 (T1): nothing stored
- FR-03 (T1, T2): Bearer guard, service refuses to start without token
- FR-04 (T1, T2): refreshed JWT returned to the caller
- SC-01 (T3): service tests and unit suite green
- SC-02 (T2): no secret in responses or logs
- SC-03 (T3): no deploy, no secret in the repository
