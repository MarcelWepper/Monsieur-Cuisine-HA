# Plan H015

Small independent changes. The expiry stores a timestamp with each entry and drops stale entries on every access. The tool file gets `os.open` with `0o600`.

Constitution check: no secrets in specs or tests (III), one spec per branch and pull request (IV), each requirement mapped to a test before it is checked (II).
