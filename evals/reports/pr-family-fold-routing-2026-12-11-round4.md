# pr family fold routing eval, round 4, 2026-12-11

Result: PASS. Both pools pass for the six-member fold. Registration: `evals/reports/pr-family-fold-routing-2026-12-11-round4/preregistration.md`, committed before any scored run, with the frozen text (`description.txt`), the arms (`arms.json`), and the held-out pool.

Frozen text, 197 characters:

> PR work: address review comments (/pr-review 1234), is a reviewer or bot claim true (dead code, race)?, babysit or triage PRs to merge, take over a PR, modernize old PR, maintainer PR/issue verdict

Before arm: the 88 skills of `.claude/skills` at main `cf5010cd1e` (2026-12-11). After arm: the fold branch, 82 skills, six predecessors removed, `pr` carrying the frozen text. Models `claude-sonnet-5-5` and `claude-opus-5-5`, host default cap and `--char-budget 80000`, 2 workers, error rows 0. A fold row is correct when the first `Skill` call names the predecessor in the before arm and `pr` in the after arm.

| Pool | Before | After | Margin | Floor | Result |
|---|---:|---:|---:|---:|---|
| Main, 24 queries, 96 rows | 91 | 87 | 8 | 83 | PASS |
| Held-out, 18 queries, 72 rows | 72 | 72 | 6 | 66 | PASS |

The held-out pool came from a fresh sonnet subagent. It saw only the pre-fold descriptions of the six predecessors and nine neighbors from main. It saw no earlier query, no result, and not the frozen text. The pool is 18 fold queries (3 per predecessor) and 3 controls (`github`, `review`, `merge-resolver`). The main pool is the dev pool of rounds 1 to 3 and counts as training data.

By member, before then after, pooled over the rows of the pool:

| Member | Main | Held-out |
|---|---|---|
| `pr-comment-responder` | 21 of 24, then 24 of 24 | 12 of 12, then 12 of 12 |
| `pr-babysit` | 22 of 24, then 16 of 24 | 12 of 12, then 12 of 12 |
| `maintainer-review` | 12 of 12, then 12 of 12 | 12 of 12, then 12 of 12 |
| `reviewer-findings` | 12 of 12, then 11 of 12 | 12 of 12, then 12 of 12 |
| `takeover` | 12 of 12, then 12 of 12 | 12 of 12, then 12 of 12 |
| `modernize` | 12 of 12, then 12 of 12 | 12 of 12, then 12 of 12 |

Main misses after: `pr:babysit-autofix-verbatim` 4 (no call 3, `pr-autofix` 1), `pr:babysit-paraphrase` 3 (no call), `pr:babysit-autofix-paraphrase` 1 (`loop`), `pr:findings-verbatim` 1 (no call). 8 of the 9 are `pr-babysit` rows, 1 is `reviewer-findings`. Held-out misses after: none.

Controls, not gating: main 46 of 48 in both arms; held-out 12 of 12 in both arms.

Held-out pool queries are close to the predecessor descriptions, so the before arm scored 72 of 72 and the pass says the fold lost nothing on that pool. The weak spot is `pr-babysit` on the main pool (16 of 24 after against 22 of 24 before), inside the margin.

Dev work before the freeze, unscored: seven texts on 144 training queries (every fold query of rounds 1 to 3, deduplicated), both models, default cap. They scored 204, 214, 217, 232, 234, 238, and 242 of 288. The frozen text is a 197 character form of the 242 text with one example removed to meet the 200 character cap. It had no dev run. Dev rows are not in this report and do not gate.

History note: the local branch was rebuilt once before the first push so that every commit that touches the skill carries the post-#8116 case tree (`evals/skills/pr/`, ADR-127 decision 9). The replaced local commits were `501e0da4eb` (merge), `9259c22bb3` (description), `ea7bd36d4d` (preregistration), and `52df7327cb` (held-out pool). Their file content is unchanged and the order is unchanged: description, preregistration, and pool all precede the first scored run. The rebuilt tree is identical to the replaced one apart from main's #8116 merge. The scored rows were produced from the replaced tree, which holds the same skill frontmatter.

Not run: the Copilot CLI arm and the shown-versus-name-only split (no harness), as in the earlier reports.
