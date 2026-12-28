# Description trim round 3 routing result, 2026-12-28

Issue #8341. Governing decision: ADR-131. The plan, the queries and the gate were committed at `8f6c530e0` (2026-12-28) before the first scored run.

## Result

Six of eight trimmed descriptions passed the per-skill gate and ship. Two failed and got their old text back.

| Skill | Own prompts correct, before to after | Prompts taken from other skills | Held-out before to after | Verdict |
|---|---|---|---|---|
| `adr-generator` | 12 to 12 | 0 to 3 | 3/3 to 3/3 | FAIL, reverted |
| `adr-review` | 12 to 9 | 0 to 0 | 3/3 to 0/3 | FAIL, reverted |
| `ai-agents-external-claims` | 11 to 12 | 0 to 0 | none | PASS |
| `llm-council` | 12 to 12 | 0 to 0 | 3/3 to 3/3 | PASS |
| `skill-doctor` | 12 to 12 | 0 to 0 | 3/3 to 3/3 | PASS |
| `skillforge` | 11 to 11 | 0 to 0 | 3/3 to 3/3 | PASS |
| `stuck-detection` | 12 to 12 | 0 to 0 | 3/3 to 3/3 | PASS |
| `using-serena-symbols` | 12 to 12 | 0 to 0 | 3/3 to 3/3 | PASS |

The counts add the three cells. The failure is one query, `adr-review:ind-r2-3`. In all three cells it moved from `adr-review` to `adr-generator`.

## Cells

36 queries for each arm and cell, one run each, 216 rows, no error rows.

| Listing cap | Model | Before correct | After correct | Cost at list price | Sum of run time | Cache read tokens | Cache write tokens | Output tokens | Uncached input tokens |
|---|---|---|---|---|---|---|---|---|---|
| lifted (80,000) | `claude-sonnet-5-6` | 35 of 36 | 34 of 36 | 2.19 USD | 389 s | 836,553 | 726,948 | 28,394 | 410 |
| lifted (80,000) | `claude-opus-5-6` | 36 of 36 | 35 of 36 | 4.05 USD | 326 s | 853,995 | 704,643 | 17,767 | 418 |
| default | `claude-sonnet-5-6` | 35 of 36 | 35 of 36 | 2.19 USD | 417 s | 838,238 | 725,411 | 29,139 | 408 |

Total: 8.43 USD.

## Visibility

`listing-visibility.json` holds what Claude Code 2.1.358 listed. At both caps, in both arms, it showed a description for all 94 entries and no name-only entry. So every scored pair is a pair with both descriptions shown, and the default cell repeats the lifted condition. `visibility-split-*.json` holds the split for each cell.

## What this does not show

- The six skills that ship were measured in a catalog that also held the two trimmed ADR descriptions. No run used the exact catalog that ships.
- Each query ran once per arm and cell. The gate finds a skill that loses requests, not a small change in rate.
- `ai-agents-external-claims` had no held-out query.

## Listing size

`scripts/skill_description_budget.py`, 2026-12-28. ListingChars is the sum of 93, the name length and the description length for each skill.

| Root | Skills | Before, at `3ab3357d9` | After | Ceiling before | Ceiling after |
|---|---|---|---|---|---|
| `src/copilot-cli/skills` | 64 | 14,674 | 14,371 | 14,869 | 14,571 |
| `src/claude/skills` | 65 | 14,974 | 14,671 | 15,169 | 14,871 |
| `.claude/skills` | 82 | 20,170 | 19,867 | 20,365 | 20,067 |

Each new ceiling is the measured value plus the 200 characters of issue #7832. The target of 12,000 is not met. The Copilot root is 2,371 characters above it.

## Rerun

```bash
R=evals/reports/description-trim-routing-round3-2026-12-28
uv run python $R/per_skill_gate.py $R
uv run python evals/skill-description-routing/observe_listing.py \
  --arms $R/arms.json --out listing-visibility.json --model claude-sonnet-5-6
```
