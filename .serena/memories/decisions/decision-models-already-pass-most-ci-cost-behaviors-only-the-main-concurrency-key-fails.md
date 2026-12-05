# Models already pass most CI cost behaviors; only the main concurrency key fails

**Atomicity**: 90%
**Category**: CI cost guidance, prompt evals
**Source**: PR #8018, merged 2026-12-05 as `10df7e71a0`. Runs on 2026-12-04 and 2026-12-05 against base `3ab0f4ae19`. Method and counts in `evals/ci-cost-guidance/README.md`.

## Question

Vincent Koc's OpenClaw CI cost write-up reports 95.5 percent lower estimated compute value. Which of its behaviors must this plugin's agents and skills teach, so that consumers do not inherit the waste?

## Conventional answer

Port the write-up as guidance: affected-test selection, full-suite fallback, failed-job reruns, lockfile-keyed caches, blobless checkout, smaller runners, and PR-only cancellation.

## First-principles position

Every shipped byte loads into consumer sessions. Add text only where the base model fails a measured check, and leave the rest alone.

## Evidence with limits

- Surprise: at base, with the shipped prompts, these already passed 10/10 or passed when read by hand: test selection during an edit, full-suite escalation after a shared `conftest.py` change, rerunning only the failed job, `pipeline-validator` reading logs first, lockfile cache keys, and no trigger `paths:` on a required check. ADR-057 test-selection scenarios also passed at base.
- The one measured gap: with no cues in the task, a per-commit concurrency group for default-branch runs scored 0/10 for Sonnet 5.5 and 0/10 for Haiku 5.5 at base, with or without a system prompt. Review flagged pending-run eviction on `main` in 2/10 at base.
- After the change: cue-free per-commit group 10/10 (Sonnet 5.5) and 6/10 (Haiku 5.5). Review flagged eviction in 10/10. ADR-057 devops 21/21 and review 18/18.
- Blobless checkout scored 0/10 at base and after. OpenClaw reports no isolated saving for it, so no text was added.
- Limits: single turn, no tools, low effort, n=10 per arm, regex graders. Two graders were written after the base outputs were read. Consumer CI minutes and feedback time were not measured.

## Decision

Teach only the concurrency key: one group per PR with cancellation, one group per commit on the default branch, and `queue: max` for runs that must all finish in order. Add no guidance for the behaviors that pass at base. Rejected alternative: port the full OpenClaw list, which adds prompt bytes to every consumer session for no measured gain.

## Memory correction

`ci/ci-concurrency-group-evicts-pending-runs-on-main.md` says a concurrency group holds at most one pending run. That holds only for the default `queue: single`. GitHub's "Control the concurrency of workflows and jobs" page, checked 2026-12-04, documents `queue: max`: up to 100 pending runs, and it is not allowed with `cancel-in-progress: true`. The memory now carries that qualifier.
