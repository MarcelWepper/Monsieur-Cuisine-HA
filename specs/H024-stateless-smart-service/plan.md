# Plan H024

1. `service/smart_service.py`: aiohttp app with `/healthz`, `/v1/login/exchange`, `/v1/smart/pair`, `/v1/smart/connect`, `/v1/smart/open-recipe`. Bearer guard, errors reduced to a code.
2. Dependency on `mcbridge` through the path of the integration folder (appended, not prepended).
3. `service/tests/check_smart_service.py`: fakes only (no Lidl, no account).
4. Local run: service tests and the unit suite. No deploy.
5. Draft PR from `claude/lidl-dienst-kopplung-senden` against main, with mocked tests and the open points.

Risks: Lidl may refuse the sign-in window route. A refused JWT refresh is reported as `lidl_refused`. Tokens in the request body are the only copy on the server while a request runs.
