# H016 CI and dependency supply chain

Status: merged in pull request 9 and released in 2.9.0 (2026-12-21). Linked: Security review of v2.8.0 by the reviewer session, relayed on 2026-12-21, finding 8.

## Scope

Files: `.github/workflows/*.yml`, `manifest.json` requirements, a Dependabot file.

## User Scenarios & Testing

### 1. A moved tag cannot change what CI runs (Priority: P2)

Given a workflow, every third-party action is pinned to a commit SHA or a version tag we chose, and the default permissions are read only.

### 2. Dependencies are watched (Priority: P2)

Given a new action or package version, Dependabot opens a pull request.

## Edge cases

- `hacs/action` and `home-assistant/actions/hassfest` were on a moving branch before this spec and are now pinned. `release.yml` needs `contents: write` only in its release job.
- `manifest.json` has `grpcio>=1.60.0` without an upper bound.

## Out of scope

The content of the tests.

## Requirements

- FR-01 Every `uses:` line in the workflows names a commit SHA or an immutable version tag, with a comment for the version.
- FR-02 Workflows set `permissions: contents: read` at the top; `release.yml` grants write only to its release job.
- FR-03 `.github/dependabot.yml` watches `github-actions` and `pip`.
- FR-04 Decision for Marcel: upper bound for `grpcio` in `manifest.json` (Home Assistant itself pins a version, so a bound can break installs).

## Success criteria

- SC-01 A check in the existing quality test module reads the workflow files and fails on an unpinned `uses:` line or a missing `permissions` key.
