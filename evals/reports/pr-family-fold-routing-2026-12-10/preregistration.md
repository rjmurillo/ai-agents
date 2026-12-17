# pr family fold routing eval, preregistration, 2026-12-10

This file is committed before any scored run of the fold. It fixes the arms, the queries, the pass rule, and the tuning budget. The result report is `evals/reports/pr-family-fold-routing-2026-12-10.md`.

The fold moves `pr-comment-responder`, `pr-babysit`, `maintainer-review`, `reviewer-findings`, `takeover`, and `modernize` into a new `pr` skill (ADR-131 Decision 5 row, approved in direction). ADR-131 Decision 2 item 2 requires queries aimed at a removed skill to reach the surviving owner at no worse than baseline minus the registered margin. Amendment 2026-12-08 D3 registers the margin for this row: 1 query run in 12, pooled across models and caps.

## Arms

- Before arm: every skill frontmatter under `src/claude/skills` and `.claude/skills` at `origin/main` `bfa03762d` (2026-12-10), 87 skills. It holds the six predecessors and no `pr`.
- After arm: the same roots in the working tree of the fold branch, 82 skills. The six predecessors are absent and `pr` is present. The description of `pr` is the only text that changes during tuning.
- Description cap: 200 characters, the per-skill cap in `scripts/skill_description_budget.json`. No grandfather entry is added.

## Queries

- Main pool (`queries.json`): 24 queries aimed at the fold, ids `pr:<surface>-<kind>`, three per surface (verbatim, close, paraphrase) over eight surfaces: respond, respond-pr-review, findings, babysit, babysit-autofix, maintainer, takeover, modernize. The queries are the rows of `evals/skill-description-routing/queries.json` written by the independent query author of the 2026-11-26 report. The correct pick is the surface's predecessor in the before arm and `pr` in the after arm (field `before_skill`).
- Neighbor controls: 12 queries for `github`, `merge-resolver`, `review`, `push-pr`, `repository-pr-recovery`, `repository-completion-proof`, and `autoplan`. The correct pick is the same skill in both arms. Controls are reported, and they do not gate.
- Held-out pool (`held-out/queries.json`): 18 queries aimed at the fold, 3 per predecessor, plus 3 controls. A separate subagent wrote them. It saw only the pre-fold descriptions of the six predecessors and three neighbor skills, and no result of any run, before any scored run. The correct pick is the predecessor in the before arm and `pr` in the after arm.

## Method

- Harness: `evals/skill-description-routing/route_cli.py`, one `claude --print` run per query and arm, `Skill` the only tool, 2 workers, `CLAUDE_CONFIG_DIR=$HOME/.claude-hub` (the owner hub).
- Models: `claude-sonnet-5-5` and `claude-opus-5-5`. A row whose `served` differs from the requested model is an error row and reruns.
- Caps: the host default, and `--char-budget 80000`.
- Scoring: the first `Skill` call of each run. A row is correct when that skill is the query's target for the arm. A row with no call, or another skill, is a miss.

## Pass rule

For each of the main and held-out pools, pool the rows aimed at the fold across 2 models and 2 caps. With N rows per arm, the margin is floor(N/12): 8 on the 96 main rows, 6 on the 72 held-out rows. The pool passes when after-arm correct rows are at least before-arm correct rows minus the margin. The eval passes when both pools pass. The margin is not overridden.

## Tuning budget

- At most 2 description rounds. A round edits the `pr` description only and reruns the after arm on the main pool. The before arm runs once.
- The held-out pool runs on the after arm once per description that ends a round, never inside a round. A held-out miss does not drive an edit to the description tested on that set.
- A held-out failure fails the eval. A second round after a held-out failure uses a held-out set from a new writer. Both sets stay in the report.
- Every round, including a failed one, is kept in the report with its description text.

## Not in scope

- The Copilot CLI arm: `route_cli.py` drives `claude --print` only, and the repository has no Copilot CLI routing harness. Recorded as debt, as Amendment 2026-12-05 did for `world-model-diagnostic`.
- The split by skills shown with a description and skills shown by name only: the harness records `listed` and no per-entry split. Recorded as debt.
