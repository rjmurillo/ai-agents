# Factory instruction changes

The factory improves itself mostly when it changes its own instructions. Each
such change goes through two skills. This page holds only what is special to
this repository. The procedure is in the skills.

| Work | Route |
|---|---|
| Change an instruction because a ruling, a failure, a rate, or an audit settled it | [`skillopt`](../../src/claude/skills/skillopt/SKILL.md), Instruction changes |
| Find which kinds of instruction change repeat, or name a new kind | [`skill-bootstrap`](../../src/claude/skills/skill-bootstrap/SKILL.md), Repeated instruction changes |

An instruction is any text that an agent reads as an order: `AGENTS.md` at any
level, a rule, a skill, an agent prompt, a page in this directory, a loop stage
prompt, a scheduled job body, or a worker brief.

## Who runs it

- **The improvement loop.** The [hypothesize](improvement-loop/prompts/hypothesize.md)
  stage names the type and the carriers. The
  [candidate](improvement-loop/prompts/candidate.md) stage makes the change and
  runs the record check. The loop's frozen baseline, candidate, and gate stages
  are the before and after eval, and they take the place of the `skillopt`
  Process. Do not run a second one.
- **June.** A ruling, or a rule defect in a protected factory page, becomes a
  reviewed PR that follows the same path. June can give it to a worker. The
  brief then names the type and the evidence, not a procedure of its own.
- **The friction judge.** It files the finding and its evidence. It does not
  change an instruction. When two filings ask for a kind of change that no type
  below covers, the second filing names `skill-bootstrap` as the next step.

This route does not change who may edit a path, any gate, or any wait. The
loop's `protected_paths` and merge gate stay as they are.

## The six types in this repository

Each type has at least two merged PRs, read on 2026-12-30.

| Type | Merged PRs | Guard tests to extend |
|---|---|---|
| `ruling-reversal` | #8519 (worker provider order), #8533 (second-family review) | `tests/factory/test_worker_model_routing.py` |
| `superseded-route` | #8516 (release milestone), #8586 (five texts that no longer matched the code) | `tests/friction_judge/test_queue_health.py` |
| `escalation-path` | #8383 (`blocked:human`), #8630 (merge rulings through Beads) | `tests/factory/test_blocked_human_standard.py`, `tests/factory/test_june_merge_route.py`, `tests/factory/test_judge_route.py` |
| `failure-rule` | #8486 (retry budget), #8484 (self-review before a PR), #8279 (maintainer review) | `tests/factory/test_retry_budget.py`, `tests/factory/test_pre_pr_self_review.py` |
| `gate-threshold` | #8483 and #8501 (harder cases), #8475 (more turns) | `tests/evals/` |
| `schema-drift` | #8571 and #8577 (friction fields), #8624 (dispatcher config) | `tests/factory/test_friction_parity.py`, `tests/factory/test_dispatcher_config.py` |

Issue #8514 shows why the sweep is needed. #8504 merged on 2026-12-25 with the
worker order that a ruling had reversed. #8519 repaired it.

## Carriers in this repository

Read each group for every change. Search for the old words as well.

1. **Orders.** The root and per-directory `AGENTS.md` files, `templates/rules/`,
   `templates/skills/`, `templates/agents/`, and `.claude/rules/`.
2. **Factory pages.** This directory, `dispatcher/`, `improvement-loop/prompts/`,
   `router/`, and the
   [friction judge](../operations/friction-judge/README.md).
3. **Machine state.** `dispatcher/routes.json`, `violations.yaml`, the schemas,
   and the tests that pin the text.
4. **Open work.** Each open PR and pushed branch that touches a carrier.
5. **Live copies.** The scheduled task prompts and job bodies in
   [Factory threads](threads.md#live-threads), June's dispatcher job body, and
   the brief of each running worker. A merge does not change these. Read each
   one back after the change and record what it says.

## Change record here

Write the record to `.project-toolkit/scratch/` in the worktree, then run:

```bash
uv run --frozen python .claude/skills/skillopt/scripts/change_record.py check \
  --repo . --record .project-toolkit/scratch/change.json
```

Put `.project-toolkit/sessions`, `.project-toolkit/memory`, and
`.project-toolkit/retrospective` in `exclude`. They are dated history. Put the
record and the output in the PR description.

An exit code of 1 with only `live-carrier-unread` left is an honest state for
an open PR. Report `CHANGED_NOT_PROPAGATED`, and name the unread copy and its
owner to June.
