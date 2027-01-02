# ADR Debate Log: re-anchor hook citations after the faster pre-commit

## Summary

- **Rounds**: 2 of 10
- **Outcome**: Consensus
- **Final Status**: unchanged
- **Scope**: line citations into `lefthook.yml` and `scripts/validation/git_hook_policy.py` in ADR-036, ADR-101, ADR-102, ADR-106, and ADR-116, and one quoted command in ADR-106.
- **Panel**: reduced panel, architect and critic. The ADR edit changes no decision and no enforcement. Each seat ran as a separate agent with a read-only brief.

The branch moves pre-commit jobs into parallel groups and starts most policy jobs with `python -m`. Lines in both files moved.

## Round 1

| Citation | Old | New | Evidence at the new range |
|---|---|---|---|
| ADR-036:18 | lines 320 to 348 of `lefthook.yml` | 390 to 418 | `generate-agents`, `generate-agent-catalog`, `stage-generated-agents` |
| ADR-101:84 | lines 217 to 221 of `lefthook.yml` | 302 to 306 | `adr-review-policy` and its glob |
| ADR-102, three places | lines 2548 to 2549 of `git_hook_policy.py` | 2596 to 2597 | the session loop and its mode flag |
| ADR-106:156 | lines 159 to 161 of `lefthook.yml` | 186 to 188 | the `session-policy` job |
| ADR-106:157 | the command by path | the command with `-m` | line 188 of `lefthook.yml` |
| ADR-116, two places | line 166 of `lefthook.yml` | 193 | the `staged-dash-policy` job |

| Agent | Position |
|-------|----------|
| architect | Disagree and commit. Each new range holds what its sentence says. The headroom test behind ADR-104:190-192 and ADR-086:294-295 matched the command by path only, so it skipped the 20 jobs that use `-m`. |
| critic | Block. ADR-101:84 still cited line 2018 of `git_hook_policy.py` for `check_adr_review_policy`, which is at line 2033. |

## Round 2

Each finding is fixed. ADR-101:84 cites line 2033. The headroom test and the container budget model accept both command forms. `memory-placement` runs after the memory links again.

| Agent | Position |
|-------|----------|
| architect | Disagree and commit stands. Its one condition, the headroom test, is fixed. No ADR decision changed after round 1. |
| critic | Accept. All the re-anchored ranges are right. |

## Stale on main before this edit

ADR-101:86, ADR-101:305, and ADR-101:432 cite a skip pair at lines 222 to 223 of `lefthook.yml`. The `adr-review-policy` job has no skip pair, at the merge base or now. This edit does not change them.

## Decision

Accepted. Apply the citation re-anchors and the quoted command. No ADR decision, status, or enforcement behavior changes.
