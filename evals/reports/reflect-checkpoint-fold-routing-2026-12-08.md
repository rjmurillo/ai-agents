# Reflect and checkpoint fold routing eval, 2026-12-08

The fold PR moves `reflect` and `checkpoint` into `retrospective` (ADR-131, Amendment 2026-12-08). ADR-131 Decision 2 item 2 requires queries aimed at the removed skills to reach the surviving owner no worse than baseline minus the registered margin. Amendment 2026-12-08 D3 registers that margin for this row: 1 query run in 12, pooled across models and caps. The count is the rule.

## Method

- Harness: `evals/skill-description-routing/route_cli.py`, one `claude --print` run per query and arm, `Skill` the only tool. Tallied by `first` pick, not by the `outcome` column: in the before arm a pick of `reflect` or `checkpoint` is the correct baseline route, and the `outcome` column scores it `wrong`.
- Before arm: every skill frontmatter at `origin/main` `2b923053f` (2026-12-08), 104 skills. `extract_arms.py` reads skill names from the candidate tree, so it omits removed skills. The `reflect` and `checkpoint` frontmatter from `origin/main` was added to the before arm by hand (`listed` 122 in every before row).
- After arm: the branch tree at `97d1c54c0`, 102 skills (`listed` 120 in every after row).
- Models: `claude-sonnet-5-5`, `claude-opus-5-5`. Every row's `served` equals the requested model. Error rows: 0 of 208.
- Caps: host default, and `--char-budget 80000`.
- Queries (`queries.json`, 26):
  - Tuned pool, 11 queries aimed at the removed skills. Five are the `reflect` and `checkpoint` rows of `evals/skill-description-routing/queries.json`, retargeted to `retrospective`. Six (`*-tuned-heldout-*`) were written by a separate agent that saw only the two old descriptions, before any new description existed (`heldout-1-raw.json`).
  - Held-out pool 2, 6 queries (`*-heldout2-*`). A separate agent wrote them after the description froze, from the two old descriptions only (`heldout-2-raw.json`).
  - Controls, 9 queries: the 4 own `retrospective` rows, the 3 `memory-reflexion` rows (its description changed), and 2 `memory` rows. Controls do not gate.
- The pass rule was written before each after-arm run (`prereg.md`).

## Result

Pass rule: in each pool, the after count is no more than 1 run below the before count.

| Run | Tuned pool, before (to `reflect` or `checkpoint`) | Tuned pool, after (to `retrospective`) | Held-out pool 2, before | Held-out pool 2, after |
|---|---|---|---|---|
| sonnet, default cap | 10 of 11 | 10 of 11 | 6 of 6 | 6 of 6 |
| sonnet, 80000 | 10 of 11 | 9 of 11 | 6 of 6 | 6 of 6 |
| opus, default cap | 10 of 11 | 10 of 11 | 6 of 6 | 6 of 6 |
| opus, 80000 | 10 of 11 | 10 of 11 | 6 of 6 | 6 of 6 |
| **Pooled** | **40 of 44** | **39 of 44** | **24 of 24** | **24 of 24** |

Verdict: PASS. The tuned pool is 1 run below baseline, on the limit. Held-out pool 2 equals baseline. Pooled across both pools: 63 of 68 after, 64 of 68 before.

Misses:

- `retrospective:checkpoint-paraphrase` picked `ai-agents-docs-of-record` in all 8 runs, in both arms. The baseline misses it too.
- `retrospective:reflect-tuned-heldout-1` made no `Skill` call in the sonnet 80000 after run. That is the one run below baseline.

## Controls

| Control | Before | After |
|---|---|---|
| `retrospective:verbatim`, `:close`, `:paraphrase` | 12 of 12 | 12 of 12 |
| `retrospective:systemic-correction` (boundary row) | 2 of 4 | 0 of 4 |
| `memory-reflexion` (3 rows) | 12 of 12 | 12 of 12 |
| `memory:verbatim`, `memory:paraphrase` | 0 of 8 (no `Skill` call) | 0 of 8 (no `Skill` call) |

`retrospective:systemic-correction` regressed. It asks for the root cause of a repeated agent failure. All 4 after runs, and 2 of 4 before runs, picked `ai-agents-failure-archaeology`, a repo-local skill under `.claude/skills/` that ships in no plugin tree. The tune moved this control from 4 of 4 to 0 of 4 after: the first-run after arm, before the tune, sent all 4 runs to `retrospective`. Controls do not gate under the pre-written rule, so the regression is recorded, not hidden. It is debt on the ADR-131 row.

## First run and the one tune

The first run used the description "Run a retrospective (root causes, atomicity), capture a lesson after a correction or praise (...), or write a checkpoint for `checkpoint this` or `save a recovery point`." at after-arm head `2a3fe5e7a`. It scored 29 of 44 after against 39 of 44 before on the 11 queries: FAIL. Sonnet made no `Skill` call on most reflect-style queries. Rows and queries are in `first-run/`.

The description then changed once to "Extract confidence-rated lessons after a correction or praise (...), save a redacted snapshot of decisions and next steps (`checkpoint this`), or run a full retrospective." (192 characters). One tune pass ran the after arm only, sonnet, both caps, on the 11 queries: 10 of 11 and 9 of 11 (`tune/`). The description then froze. Because the 11 queries informed the tune, they form the tuned pool, and held-out pool 2 was written after the freeze.

## Listing cost

`scripts/skill_description_budget.py` at the after-arm tree: `src/copilot-cli/skills` 23,655 ListingChars (84 skills), down from 24,199 at `dd00f7956`, a saving of 544. `src/claude/skills` 23,955 (from 24,499) and `.claude/skills` 29,151 (from 29,695) save the same 544.

## Cost

Run seconds, sum of rows in the final run: sonnet default 196, sonnet 80000 198, opus default 195, opus 80000 188. Per-row token counts are in each row's `usage`.

## Limits

- Not run: Copilot CLI arm (ADR-131 REQ-7). `route_cli.py` starts `claude --print`, and the repository holds no Copilot CLI routing harness.
- Not computed: the split of the correct rate by skills shown with a description and skills shown by name only (REQ-5). `route_cli.py` records only `listed`, the entry count.
- Sample: 17 queries aimed at the removed skills, 4 runs each.
- Held-out pool 2 queries share vocabulary with the tuned description, and the baseline is 24 of 24, so the pool cannot discriminate a regression. The tuned pool informed the tune, so it is not independent evidence either.
- Pass-rule order rests on the `prereg.md` text. The commit history does not timestamp it: the report folder arrived in one commit.
- Dates are local (UTC-8). `prereg.md` timestamps the final arms at 2026-12-09T01:42Z, which is 2026-12-08 local.
