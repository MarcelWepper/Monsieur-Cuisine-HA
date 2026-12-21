# Plan H011

Extend the existing URL validation tests with the refused and accepted hosts, then change the one check in `firebase_sync.py` and let the other call sites use it. Compare the host exactly (parsed hostname, suffix match with a leading dot), never with a substring.

Constitution check: no secrets in specs or tests (III), one spec per branch and pull request (IV), each requirement mapped to a test before it is checked (II).
