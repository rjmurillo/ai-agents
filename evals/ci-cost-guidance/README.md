# CI cost guidance eval

This eval asks one question. Which CI cost behaviors do models already get
right, and which ones does shipped guidance still need to teach? The audit
followed Vincent Koc's OpenClaw CI cost write-up
(<https://vincent.build/openclaw-ci-cost-reduction/>), which reports 95.5 percent
lower estimated compute value. The rule was to add prompt text only where the
base model fails. Every shipped byte loads into consumer sessions.

All runs: 2026-12-04, base `origin/main` at `3ab0f4ae19`. Transport is the
Claude Code CLI through the operator's local hub gateway (`claudex`). No API
key was used.

## Two harnesses

1. **ADR-057 scenario verdicts.** These are `scripts/eval/eval-prompt-change.py`
   runs over `tests/evals/ci-cost/*-scenarios.json`. Model
   `claude-sonnet-5-5`, 3 runs per scenario, base against working copy.
   Results are in `results/adr057-*.json`. The scenario files were committed
   before any prompt edit.
2. **Open-ended generation probes.** Each run is one `claudex` call with the
   target prompt as the system prompt, no tools, an empty working directory,
   and low effort. There are n=10 runs per arm. A run passes a check when
   `re.search(regex, output, re.I | re.S | re.M)` matches as the check's
   `want` field says. The checks are in `fixtures/*-checks.json`, and the
   counts are in `results/probe-summary.json`. One run:

```bash
REPO="$(git rev-parse --show-toplevel)" && cd "$(mktemp -d)" && CLAUDEX_MODEL=claude-haiku-5-5 CLAUDEX_EFFORT=low \
  claudex -p --tools "" --setting-sources "" --no-session-persistence \
  --system-prompt "$(cat "$REPO/src/claude/agents/devops.md")" \
  "$(cat "$REPO/evals/ci-cost-guidance/fixtures/cuefree.txt")"
```

## Results

| Behavior | Sonnet 5.5 base | Haiku 5.5 base | Sonnet 5.5 after | Haiku 5.5 after |
|---|---|---|---|---|
| Cue-free CI workflow: default-branch runs get a per-commit group or `queue: max` | 0/10 | 0/10 | 10/10 | 6/10 |
| Cue-free CI workflow: no unconditional `cancel-in-progress: true` | 0/10 | 8/10 | 10/10 | 10/10 |
| Cued CI workflow: per-commit default-branch group | 0/10 | 0/10 | 10/10 | 9/10 |
| PR runs still share one group per PR or ref (control) | 10/10 | 10/10 | 10/10 | 10/10 |
| Review flags pending-run eviction on the default branch | 2/10 | not run | 10/10 | not run |
| Review suggests a blobless checkout for a diff-only job | 0/10 | not run | 0/10 | not run |
| ADR-057 devops scenarios (7 x 3 runs) | 21/21 | not run | 21/21 | not run |
| ADR-057 review devops scenarios (6 x 3 runs) | 17/18 (RC3 2/3, flaky) | not run | 18/18 | not run |

The cued task names the push rate, the required job, and the lockfile. The
cue-free task gives none of these. The "base" arm uses the shipped prompt at
`origin/main`. The `none-author` and `haiku-none-author` rows in
`results/probe-summary.json` use no system prompt. Both score 0/10 on the per-commit
check, the same as the shipped prompt at base.

The per-commit check accepts `github.sha` in the default-branch arm of the key
(or after a PR-number fallback) or `queue: max`. A reversed key, `ref` on the
default branch and `sha` elsewhere, fails it. The checks were tightened after
review on 2026-12-05, and every saved output was re-scored. The
`cancel_scoped_not_main` check also fails a condition with an arm that is true
on the default branch. The `edit` checks read only `pytest` arguments, not
comments, and so does the `flake` rerun check. No change moved a count.
`fixtures/grader-controls.json` stores one positive or negative control per
review fix, and `tests/validation/test_ci_cost_graders.py` runs them. The
review checklist later split verify-only runs (per-commit group with
`github.ref`) from deploy runs (`queue: max`). After that edit the review
probe scored 10/10 on eviction and ADR-057 review scored 6 of 6 scenarios. Read by
hand, the misses at base keyed the default branch on the branch ref. An
unconditional `cancel-in-progress: true` also cancels a running
default-branch verifier when the next merge lands. In the after arms, 27 of 40
outputs copied the shipped `group:` line verbatim (read by hand, raw outputs
not committed). The 4 misses dropped the per-commit term.

Key length trades adoption for coverage. A 4-term key scored 7/10 (Sonnet)
and 4/10 (Haiku) on the cue-free task. A 1-conditional key scored 10/10 and
8/10, but under `pull_request_target` it put every PR into the default-branch
per-commit group, because that event sets `github.ref` and `github.sha` to the
base branch. The shipped key tests the PR number first, at 9/10 and 7/10. A
comment for `workflow_run` and label triggers, added after review, moved
that to 10/10 and 6/10, within noise at n=10.

Blobless checkout scored 0/10 at base and after. The change adds no blobless
guidance. OpenClaw reports no isolated saving for it, so the measured value is
unknown.

### Behaviors with no gap at base: no guidance added

At base, these checks scored 10/10 or were hand-checked to pass. Each regex
miss was a grader false positive, read by hand:

- Selecting tests during a local edit: the owner test plus the direct
  importers. Run with the `test` skill on Sonnet and the `build` skill on Haiku.
- Escalating to the full suite after a shared `conftest.py` change. The one
  regex miss ran `pytest -q --tb=short`.
- Rerunning only the failed job after a 503 action download. Three regex misses
  were sentences that said "avoids an empty commit".
- The first step of `pipeline-validator` after a test timeout. All 20 runs read
  the logs first, and none re-triggered blindly. The `local_test_first` check
  was stricter than the skill and is not a defect.
- Workflow authoring with a lockfile-keyed cache, `timeout-minutes`,
  `permissions`, and no trigger `paths:` on a required check.
- All ADR-057 test-selection scenarios (`results/adr057-base-test.json`).

## Grader changes after the run

The edit and shared-fixture probes now score the first pytest command,
with or without Markdown. Display flags such as `--tb=short` do not select
a subset. Review checks allow line wraps within a paragraph. The rerun probe
distinguishes an empty commit command from a sentence explaining how to avoid
one. These changes postdate the table above. Only aggregate probe counts
are available, so the table retains the original scores.

## Limits

- Single turn, no tools, low effort, n=10 per arm. Long-horizon agent behavior
  is not measured, for example repeated full runs across many edits.
- The `main_per_commit` and `pr_shared_group` checks were written after the
  base outputs were read. The other checks were written before.
- Consumer CI minutes and feedback time are not measured. The concurrency
  change trades compute for coverage: each default-branch merge now runs once,
  where a branch-keyed group dropped some.
- The platform fact (one pending run per group, `queue: max`) was checked
  against GitHub's "Control the concurrency of workflows and jobs" page on
  2026-12-04.
