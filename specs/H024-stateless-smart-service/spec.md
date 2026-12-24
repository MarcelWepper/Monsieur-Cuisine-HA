# H024 Stateless Smart service: pair and open recipes without Home Assistant (stage 2, one household)

Status: in progress (branch `claude/lidl-dienst-kopplung-senden`). Linked: IHateCooking spec 103 (sign-in window, draft PR 109), H001 (sign-in and pairing), H007 (waking the Smart; not needed here).

## Scope

Marcel-Rene accepts the risk of the unofficial Lidl interface and wants to test a route without Home Assistant for his own household. Home Assistant stays a second route. Per household only one route is active. This spec covers the service that calls the cloud on the phone's behalf. It does not cover live status (a later stage) and it does not cover a public release.

## User Scenarios

1. The app sends the Lidl code and verifier once; the service returns the Tecpal JWT. The app keeps the JWT and the Lidl refresh token.
2. The app sends the Smart's pairing QR text; the service returns the Smart's command token. The app keeps it.
3. The app asks to open a recipe; the service connects to the Smart and sends the request. Only "ok" (and a refreshed JWT, if one was issued) comes back.

## Requirements

- FR-01 The service imports `mcbridge` from the integration folder. It does not copy it (T-H024).
- FR-02 The service stores nothing: no database, file or cache (T-H024).
- FR-03 Every request except `/healthz` needs `Authorization: Bearer <MC_SERVICE_TOKEN>`, compared in constant time. Without that environment variable the service does not start (T-H024).
- FR-04 A refreshed JWT is returned to the caller, because the service keeps nothing (T-H024).
- SC-01 Service tests pass (7 with fakes only), and the unit suite in `tests/` stays green (373). Local, no Lidl request (T-H024).
- SC-02 No token, password or upstream body appears in a response, a log line or an error text. Tested with a fake that raises an error containing the secrets (T-H024).
- SC-03 No deploy, no production configuration, no secret in the repository (T-H024).

## Out of scope

Live status, the Smart's connection state for other controllers, a Cloud Run deployment, the choice of region and the monthly cost (decided after the sign-in test by Marcel-Rene).

## Open points

- The service tests are not yet part of CI. They run from `service/tests` on their own, because `tests/` puts the integration folder first on `sys.path` and that shadows the standard `http` package. CI wiring is a follow-up.
- Whether Lidl accepts the sign-in window route is not proven. Only Marcel-Rene's own sign-in on a phone shows it.
