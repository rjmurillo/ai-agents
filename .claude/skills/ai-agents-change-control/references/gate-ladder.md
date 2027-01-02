# Gate Ladder and Commit Discipline

Consult this before your first push in a session. SKILL.md Phase 3 names the rule; the division of labor, the rung table, the install commands, and the incident that set and then removed the commit caps live here.

<!-- vendor-portability: contributor-facing knowledge pack for the rjmurillo/ai-agents repo itself; intentionally references upstream paths (.agents/, .claude/, scripts/, build/) because its audience is repo contributors, not plugin consumers (issue #2050) -->

## Local hooks are fast feedback, and CI is the gate

A developer can skip any local hook, so CI enforces, and most hook jobs only save time. An agent never skips a hook: `--no-verify` stays banned. A few blocking checks have no CI twin, such as the review marker check at pre-push. For those, the hook is the only gate. The owner set this rule on 2027-01-01. ADR-135 records it, with the CI owner of each check that left a hook.

| Work | Local hook | CI |
|---|---|---|
| Format and style | Fix the staged files and stage them again | Check, blocking |
| Lint and type checks | Changed files only | Whole tree or changed-file ratchet, blocking |
| Secret scan | Staged changes | Each commit in the change, blocking |
| Unit tests | None by default. At most the affected tests | Full suite, blocking |
| Integration and end-to-end tests | Never | Blocking |
| Builds, and Semgrep and CodeQL analysis | Never | Blocking |
| Dependency audits | Never | Run and report |

Rules for a change to a hook or a CI check:

1. Pre-commit reads staged files and aims at 5 seconds or less. A safe fixer fixes and stages again. It does not fail the commit.
2. Pre-push holds ref guards and checks of the changed files. It runs no test suite, no build, and no security scan. One exception: `workflow-local-run` runs `act` on a changed workflow that a pull request into `main` can leave out.
3. CI assumes that no hook ran. The `hook-replay` job in `pytest.yml` runs the real pre-commit hook over the change, so a new pre-commit job needs no second list.
4. Remove a check from a hook only when a named CI job runs it. If none does, add it to CI in the same change, or keep the check local and say why in the pull request.
5. Make slow CI faster in CI: parallel jobs, split tests, shallow clones, caches. Do not move the work to a developer machine.

ADR-135, Decision 6 of its amendment, lists the few jobs that stay local with no CI twin.

## The gate ladder

The rungs run in order of feedback cost. An early rung saves a CI round trip. Rung 3 enforces. Rungs 1 and 2 are the only gate for the local-only checks in ADR-135.

| Rung | Gate | Command or trigger | What runs |
|------|------|--------------------|-----------|
| 1 | Pre-commit hook | Automatic on `git commit` through Lefthook | The named jobs in `lefthook.yml`, on the staged files |
| 2 | Pre-push hook | Automatic on `git push` through Lefthook | The named jobs in `lefthook.yml`, on the files in the push range |
| 3 | CI required checks | Push and PR events | `pytest.yml`; `pr-validation.yml` (commit count is advisory only, no block); CodeQL, drift, and plugin-bump workflows. Nine deterministic contexts are pinned in `scripts/ci/ruleset_required_contexts.py:REQUIRED_CONTEXTS`. Neither AI specialist verdicts nor committed session logs block merge; their workflows were deleted. No job declares an `agent-*` environment since 2026-11-25: every such job was deleted (ADR-057, the `/spec` CI leg amendment of 2026-11-25) |

`uv run python scripts/validation/pre_pr.py` is optional and on demand. It runs the gates of the CI job `pre-pr-gates`, and `--quick` skips the slow ones. Use it to reproduce a red job, or before a push that changes many gated files. For most changes, run the tests of the changed code and let CI do the rest. Exit codes per ADR-035: 0 pass, 1 logic failure, 2 config error.

Local Git hooks only run after Lefthook is installed. Run
`uv run --frozen lefthook install --reset-hooks-path`, then verify with
`uv run --frozen lefthook check-install`.

`pre_pr.py` does not run `check-install`. Its checksum is shared by every
linked worktree, so it fails in a sibling whose hooks are fine (issue #4789).
Two gates cover the ground instead (`scripts/validation/checks_plugin.py`).
`Lefthook Installed` runs `uv run --frozen lefthook version` from the active
checkout. `Git Hook Health (core.hooksPath)` reads the installed `pre-push` and
requires Lefthook's complete generated dispatch command as its final command.
The first proves the pinned runtime starts; the second proves Git will run a
hook that dispatches Lefthook. Neither executes the shim. Unless `LEFTHOOK_BIN`
is set, the shim calls the configured `lefthook_runner.py` on every platform,
which tries `uv run --frozen lefthook`, then `lefthook` on `PATH` or in
`node_modules/.bin`, then exits 3.
`tests/test_lefthook_integration.py` pins and runs that order (issue #5491).

## Commit discipline has no automated ceiling

| Rule | State | Note |
|------|-------|------|
| Files per commit | No hook measures this | `check_atomic_commit` was demoted to advisory (issue #5241, ADR-100 item 2), then deleted outright (ADR-100, issue #5241). `.claude/rules/universal.md` SHOULD 5 stays as author guidance, not a measured number |
| Commits per PR | No hook or CI step measures this | `scripts/validation/pr_commit_count.py` and the `pr-validation.yml` steps that read its status were deleted (ADR-100, issue #5241). The former 20/40-commit block and its `commit-limit-bypass` human-only label were removed earlier (issue #5233): that block required local, pre-push verification of a GitHub label that a sandboxed harness cannot always perform, and the only way through an unverifiable-but-satisfied gate was an expensive stacked-branch workaround <!-- orphan-ref-ignore --> |
| Lint scope | Changed files only | PR #908 fix: scope `markdownlint --fix` to `git diff --name-only` output, never `**/*.md` |

<!-- citation-freshness: ignore -- retro line 6 holds the 228-comment stats; the checker anchors on the later markdownlint span -->
The story behind the original caps. PR #908 (January 2026) grew to 228+ comments, 59 commits, 95 files, and 5,060 additions (`.project-toolkit/retrospective/2026-01-15-pr-908-comprehensive-retrospective.md:6`). More than half the diff was collateral: the session protocol at the time mandated an unscoped `markdownlint --fix **/*.md`, which reformatted memory files across the repo (53 memory-file changes, 56% of the diff; five-whys at retro lines 285-298). Review became impossible and feedback arrived late on everything. `pre_pr.py` itself and the scoped-lint rule date from that retrospective and remain in force. The 20-commit block that also came out of it was removed in issue #5233, once the human-only bypass label it relied on turned out to force the exact kind of PR sprawl (a whole new stacked branch and PR to route around an unverifiable local check) that the original cap existed to prevent. Its advisory successors (the file-count and commit-count notices) ran for a while longer, then the repository owner decided they cost hook and CI time for output nobody acted on and deleted them outright (ADR-100, issue #5241). Splitting a large PR is still good practice for reviewability; no tool suggests or requires it anymore.
