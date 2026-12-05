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
2. **Open-ended generation probes.** `probe.py` runs `claudex -p` with the
   target prompt as the system prompt, no tools, an empty working directory,
   low effort, and n=10. It grades each output with the regex checks in
   `fixtures/*-checks.json`. Counts are in `results/probe-summary.json`.

```bash
PROBE_MODEL=claude-haiku-5-5 python3 evals/ci-cost-guidance/probe.py \
  haiku-cuefree-after src/claude/agents/devops.md \
  evals/ci-cost-guidance/fixtures/cuefree.txt \
  evals/ci-cost-guidance/fixtures/author-checks.json 10
```

## Results

| Behavior | Sonnet 5.5 base | Haiku 5.5 base | Sonnet 5.5 after | Haiku 5.5 after |
|---|---|---|---|---|
| Cue-free CI workflow: default-branch runs get a per-commit group or `queue: max` | 0/10 | 0/10 | 10/10 | 10/10 |
| Cue-free CI workflow: no unconditional `cancel-in-progress: true` | 0/10 | 8/10 | 10/10 | 10/10 |
| Cued CI workflow: per-commit default-branch group | 0/10 | 1/10 | 10/10 | 10/10 |
| PR runs still share one group per PR (control) | 10/10 | 10/10 | 10/10 | 10/10 |
| Review flags pending-run eviction on a branch-keyed group | 7/10 | not run | 10/10 | not run |
| ADR-057 devops scenarios (7) | 100% | not run | 100% | not run |
| ADR-057 review devops scenarios (6) | 100% | not run | 100% | not run |

The cued task names the push rate, the required job, and the lockfile. The
cue-free task gives none of these. On the cue-free task, Sonnet wrote
`group: <workflow>-<ref>` with `cancel-in-progress: true` in all 10 base runs.
That cancels a running default-branch verifier when the next merge lands. In
39 of 40 after runs the model copied the shipped snippet verbatim.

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
- The guidance lives in the devops partial, which renders every shipped devops
  agent. `templates/agents/devops.shared.md` and the `docs/agent-catalog.md` it
  feeds do not carry it, because the NL structural debt ratchet refuses a
  second copy of the block.
