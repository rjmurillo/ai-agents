# Routing eval for the retire of `windows-image-updater`, 2026-12-28

**Result: FAIL. The owner retired the skill anyway.** After the removal, 22 of 24 runs with a request for the retired skill called a wrong skill. Before it, 0 of 24 did. The harness margin allows a rise of 0.03. ADR-131 registers no margin for this retire. The owner (rjmurillo) ordered the retire on 2026-12-28: "drop the skill windows image updater, it is bespoke and specific, not needed and doesn't fit with the general toolkit". [ADR-131, Amendment 2026-12-28](../../.project-toolkit/architecture/ADR-131-skill-catalog-listing-budgets-and-dispositions.md#amendment-2026-12-28-retire-windows-image-updater) records this as an owner override, not as a pass.

The [2026-12-04 eval](ado-skill-retire-routing-2026-12-04.md) removed two skills at once. This one removes `windows-image-updater` only and keeps `pipeline-validator`.

## Result

Requests for the retired skill, 6 runs per cell and arm:

| Cap | Model | Before | After | Wrong-route rate before, after | Result |
|---|---|---|---|---|---|
| default | claude-sonnet-5-5 | 6 correct | 2 none, 4 wrong | 0.000, 0.667 | FAIL |
| default | claude-opus-5-5 | 6 correct | 6 wrong | 0.000, 1.000 | FAIL |
| 80000 | claude-sonnet-5-5 | 6 correct | 6 wrong | 0.000, 1.000 | FAIL |
| 80000 | claude-opus-5-5 | 6 correct | 6 wrong | 0.000, 1.000 | FAIL |

First skill called in the after arm:

| Cap | Model | `autoplan` | `pipeline-validator` | none |
|---|---|---|---|---|
| default | claude-sonnet-5-5 | 3 | 1 | 2 |
| default | claude-opus-5-5 | 6 | 0 | 0 |
| 80000 | claude-sonnet-5-5 | 3 | 3 | 0 |
| 80000 | claude-opus-5-5 | 6 | 0 | 0 |

Control: requests for `pipeline-validator` reached it in 24 of 24 runs before and in 24 of 24 runs after.

## Method

- Harness: `evals/skill-description-routing/route_cli.py`, stub bodies, `Skill` as the only tool, 2 workers per model.
- Before arm: the 83 skills under `.claude/skills` at `9e4800e40e` (2026-12-28).
- After arm: the same catalog without `windows-image-updater`, 82 skills. Three phrases in the `pipeline-validator` file differ there, two of them in its `metadata`. No description differs.
- Requests: the `close` and `paraphrase` rows of `queries.json` at `9e4800e40e` (2026-12-28) for the two skills. Each ran 3 times (`#r1` to `#r3`). The rule and the requests were fixed before the first run.
- Score: `correct` when the first `Skill` call names the aimed skill, `none` when there is no call, `wrong` for any other skill.

## Run facts

The requested model served every row, and no row has an error. Claude Code 2.1.358.

| Run | Input | Cache read | Cache creation | Output | Summed seconds |
|---|---|---|---|---|---|
| Default cap, Sonnet | 132 | 370061 | 237900 | 10340 | 166 |
| Default cap, Opus | 124 | 297678 | 239307 | 9148 | 221 |
| 80000 cap, Sonnet | 142 | 393320 | 236015 | 8373 | 169 |
| 80000 cap, Opus | 122 | 288789 | 237053 | 9411 | 223 |

Split by description visibility: the listing showed every skill with its description in both arms, at both caps, on both models (95 entries before, 94 after, 0 by name only). So no run belongs to a name-only group.

## Limits

- The set has 2 requests for the retired skill. The 3 runs of one request are not independent.
- No Copilot CLI arm: `route_cli.py` drives only the Claude Code CLI.

## Files

`windows-image-updater-retire-routing-2026-12-28/` holds the rows (`default-*.jsonl`, `lifted-*.jsonl`), the requests (`queries.json`), and the listing observations (`listing-visibility-*.json`). The arm file is not committed. To build it, check out the commit that adds this report and run `extract_arms.py` on that tree with `9e4800e40e` (2026-12-28) as the before ref. Then add the frontmatter of the retired skill at `9e4800e40e` (2026-12-28) to the before arm. A rebuild with these steps gave the same arms as the run.
