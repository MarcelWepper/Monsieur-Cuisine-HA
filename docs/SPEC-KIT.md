# Spec-driven work

All changes to this integration follow its [constitution](../.specify/memory/constitution.md). A change belongs to one spec in [`specs/`](../specs/README.md). The work uses [GitHub Spec Kit](https://github.com/github/spec-kit) 1.5.1 with the Claude Code skills in `.claude/skills/speckit-*`.

| Step | Skill | Result |
|---|---|---|
| Rules, only when they change | `/speckit-constitution` | Updated constitution |
| New requirement | `/speckit-specify` | `specs/HNNN-name/spec.md` with `FR-NN` and `SC-NN` |
| Open questions | `/speckit-clarify` | Decisions recorded in `spec.md` |
| Design | `/speckit-plan` | `plan.md` with test approach |
| Split the work | `/speckit-tasks` | `tasks.md` with a file list under `## Files` |
| Consistency | `/speckit-analyze` | Conflicts resolved before code |
| Build | `/speckit-implement` | One slice with tests |
| Gaps | `/speckit-converge` | Code compared with the spec |

Spec IDs here are `H001`, `H002`, … so that they never collide with the IHateCooking specs `001`–`034`. Link a related IHateCooking spec or board task in `spec.md`.

## Checks

```bash
./scripts/spec-context --check          # index, FR to task coverage, constitution
./scripts/spec-context H009             # load one packet
./scripts/spec-gate H009 FILE...        # are the files planned in tasks.md?
git config core.hooksPath .githooks     # run the gate before each commit
IHC_SPEC=H009 git commit ...            # name the spec for the gate
```

Spec Kit's own scripts find a spec through its folder: `SPECIFY_FEATURE_DIRECTORY=$PWD/specs/H009-firebase-relay .specify/scripts/bash/check-prerequisites.sh --json --require-spec --require-tasks --include-tasks` passes for all ten specs (checked 2026-12-21).

The gate lists files under `## Files` in `tasks.md`. It ignores specs, docs and top-level Markdown. CI runs `./scripts/spec-context --check` on every pull request. These checks verify structure and paths. They do not prove behavior: each `FR-NN` still needs a test or a recorded check, which review reads.

## Existing work

Features written before this process get a draft spec after the fact. The spec states what the code and tests show, marks a requirement as covered only after the test body was read, and lists the rest as open.
