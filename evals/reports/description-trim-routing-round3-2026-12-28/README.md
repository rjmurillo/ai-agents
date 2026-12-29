# Description trim round 3 routing result, 2026-12-28

Issue #8341. Governing decision: ADR-131. The plan, the queries and the gate were committed at `8f6c530e0` (2026-12-28) before the first scored run.

## Result

Six of eight trimmed descriptions passed the per-skill gate. Two of them ship: `llm-council` and `stuck-detection`. The two that failed got their old text back. Four that passed also got their old text back, because an existing test or gate needs words that the trim removed.

| Skill | Own prompts correct, before to after | Prompts taken from other skills | Held-out before to after | Verdict |
|---|---|---|---|---|
| `adr-generator` | 12 to 12 | 0 to 3 | 3/3 to 3/3 | FAIL, reverted |
| `adr-review` | 12 to 9 | 0 to 0 | 3/3 to 0/3 | FAIL, reverted |
| `ai-agents-external-claims` | 11 to 12 | 0 to 0 | 3/3 to 3/3 (kind `heldout-final`) | PASS, reverted for the SKIP gate |
| `llm-council` | 12 to 12 | 0 to 0 | 3/3 to 3/3 | PASS |
| `skill-doctor` | 12 to 12 | 0 to 0 | 3/3 to 3/3 | PASS, reverted for the SKIP gate |
| `skillforge` | 11 to 11 | 0 to 0 | 3/3 to 3/3 | PASS, reverted for a test pin |
| `stuck-detection` | 12 to 12 | 0 to 0 | 3/3 to 3/3 | PASS |
| `using-serena-symbols` | 12 to 12 | 0 to 0 | 3/3 to 3/3 | PASS, reverted for a test pin |

The counts add the three cells. The failure is one query, `adr-review:ind-r2-3`. In all three cells it moved from `adr-review` to `adr-generator`.

The pins are `test_skillforge_redirect_covers_every_moved_trigger` and `test_distinguishing_request_terms_keep_their_owner_visible`. The SKIP gate is `scripts/validation/check_skill_skip_clauses.py`. It needs a "Do NOT use for X (use Y)" clause in each skill whose name starts like a sibling, and the trim removed that clause. No test or gate changed.

## Cells

36 queries for each arm and cell, one run each, 216 rows, no error rows.

| Listing cap | Model | Before correct | After correct | Cost at list price | Sum of run time | Cache read tokens | Cache write tokens | Output tokens | Uncached input tokens |
|---|---|---|---|---|---|---|---|---|---|
| lifted (80,000) | `claude-sonnet-5-6` | 35 of 36 | 34 of 36 | 2.19 USD | 389 s | 836,553 | 726,948 | 28,394 | 410 |
| lifted (80,000) | `claude-opus-5-6` | 36 of 36 | 35 of 36 | 4.05 USD | 326 s | 853,995 | 704,643 | 17,767 | 418 |
| default | `claude-sonnet-5-6` | 35 of 36 | 35 of 36 | 2.19 USD | 417 s | 838,238 | 725,411 | 29,139 | 408 |

Total: 8.43 USD. The cost is the token counts at the list prices per million tokens of 2026-12-28: Opus 5.6 at 4 in, 20 out, 0.20 cache read and 5 cache write; Sonnet 5.6 at 2, 10, 0.10 and 2.50. The wall time was not recorded. Two workers ran each cell, so it is at least half of the summed run time.

## Visibility

`listing-visibility.json` holds what Claude Code 2.1.358 listed. At both caps, in both arms, it showed a description for all 94 entries and no name-only entry. So every scored pair is a pair with both descriptions shown, and the probe saw the same description coverage at both caps. `visibility-split-*.json` holds the split for each cell.

## What this does not show

- The two skills that ship were measured in a catalog that also held the six trimmed descriptions that went back. No run used the exact catalog that ships.
- Each query ran once per arm and cell. The gate finds a skill that loses requests, not a small change in rate.
- The gate script prints `0/0` held-out for `ai-agents-external-claims`, because it counts only the kind `heldout-r2`. Its one held-out query has the kind `heldout-final`. It counts in the own-prompt column.
- No Copilot CLI arm ran, for the reason in `PLAN.md`.

## Listing size

`scripts/skill_description_budget.py`, 2026-12-28. ListingChars is the sum of 93, the name length and the description length for each skill.

| Root | Skills | Before, at `7ba2fd794` (2026-12-28) | After | Ceiling before | Ceiling after |
|---|---|---|---|---|---|
| `src/copilot-cli/skills` | 64 | 14,674 | 14,567 | 14,869 | 14,767 |
| `src/claude/skills` | 65 | 14,974 | 14,867 | 15,169 | 15,067 |
| `.claude/skills` | 82 | 20,170 | 20,063 | 20,365 | 20,263 |

Each new ceiling is the measured value plus the 200 characters of issue #7832. The target of 12,000 is not met. The Copilot root is 2,567 characters above it.

## Rerun

```bash
R=evals/reports/description-trim-routing-round3-2026-12-28
uv run python $R/per_skill_gate.py $R
uv run python evals/skill-description-routing/observe_listing.py \
  --arms $R/arms.json --out $R/listing-visibility.json --model claude-sonnet-5-6
```
