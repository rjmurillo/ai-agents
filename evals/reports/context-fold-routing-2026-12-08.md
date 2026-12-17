# Context fold routing eval, 2026-12-08

The fold PR moves `context-gather` and `context-hub-setup` into `research` (ADR-131, Amendment 2026-12-08). `context-optimizer` stays its own skill. ADR-131 Decision 2 item 2 requires queries aimed at the removed skills to reach the surviving owner no worse than baseline minus the registered margin. Amendment 2026-12-08 D3 registers that margin: 1 query run in 12, pooled across models and caps.

Verdict: PASS. Folded first set: 24 of 24 after against 24 of 24 before. Independent held-out set: 38 of 40 after against 36 of 40 before. No tuning round ran on this description.

This is the second attempt. The first attempt folded all three skills into `research` and failed the margin on its held-out set. Its report and rows are in [`context-fold-routing-2026-12-08/first-attempt/`](context-fold-routing-2026-12-08/first-attempt/report.md). The owner then split the row: fold `context-gather` and `context-hub-setup` only, and keep `context-optimizer`.

## Method

- Harness: `evals/skill-description-routing/route_cli.py`, one `claude --print` run per query and arm, `Skill` the only tool, run with `CLAUDE_CONFIG_DIR=$HOME/.claude-hub` (attested: the rows carry no config-dir field). Tallied by the `first` pick: in the before arm a pick of the old skill (`before_skill` in the query file) is the correct baseline route.
- Before arm: every skill frontmatter at `origin/main` `57ec46508` (2026-12-09T03:17Z), 100 skills, the two old skills included (`listed` 118 in every before row). Symlink targets were read with `git ls-tree` and `git show`, because `extract_arms.py` omits skills the candidate tree removed. `origin/main` `d562b4799` (2026-12-09T03:56Z) changes no file under `templates/skills`, `src/claude/skills`, `src/copilot-cli/skills`, or `.claude/skills`, and an arms rebuild against it is equal to `arms.json`.
- After arm: the branch tree at `55aee97cb` (2026-12-08), 98 skills (`listed` 116 in every after row). An arms rebuild at the merged head `5bd931a9e` is equal to `arms.json` in every key and field. The branch later merged `origin/main` `e38367164`, which folds three more skills into `plan`; the merged head ships 95 skills in `.claude/skills`. The eval did not re-run on that catalog. Both folded pools passed with no run below baseline.
- The arms differ in the two removals and in the `research` and `context-optimizer` descriptions. `research`, `steering-matcher`, and `using-serena-symbols` also differ in `metadata` (routing intents and invoker names).
- Models: `claude-sonnet-5-5`, `claude-opus-5-5`. Every row's `served` equals the requested model. Error rows: 0 of 232.
- Caps: host default, and `--char-budget 80000`.
- Runs: each query runs once per arm in each of 4 cells (2 models by 2 caps), so a query contributes 4 runs per arm to a pooled count.
- Pass rule: pre-registered in [`prereg.md`](context-fold-routing-2026-12-08/prereg.md) before any after-arm run. Git cannot show the order, because `prereg.md` was committed with the rows; its scratch copy was written at 19:55 local time and the first row file at 19:57. In each folded pool, after >= before minus floor(runs / 12): at most 2 runs below in the 24-run first set, at most 3 below in the 40-run held-out set. Controls do not gate. One tuning round allowed.
- Queries:
  - First set ([`queries.json`](context-fold-routing-2026-12-08/queries.json), 19): the 6 `context-gather` and `context-hub-setup` rows of `evals/skill-description-routing/queries.json`, retargeted to `research`; 3 own `research` rows; 3 `context-optimizer` rows, kept targeted at `context-optimizer` as controls; neighbor controls, 7 rows across 5 skills (`skillforge`, `prompt-engineer`, `memory-search`, `skillopt`, `using-serena-symbols`).
  - Held-out ([`held-out/queries.json`](context-fold-routing-2026-12-08/held-out/queries.json), 10): five gather and five hub-setup queries from an independent writer. A separate sonnet subagent saw only the two pre-fold descriptions, never the new `research` description, and wrote the queries. Its raw output is [`held-out/writer-raw.json`](context-fold-routing-2026-12-08/held-out/writer-raw.json); every query text matches it.
- Scoring ran from the rows, not through `scripts/eval/` tooling. The tallies reproduce from the committed `.jsonl` files by counting `first` against `skill` (after) or `before_skill` (before).

`research` description, after arm (175 chars; main is 180): "Use for \`research this topic\` (analysis, issue); \`gather context\` before planning (memory, Context7, DeepWiki, web); \`set up context hub\` (Serena, Context7 MCP prerequisites)."

## Result

| Cell | First set, folded, before | First set, folded, after | Held-out, before | Held-out, after |
|---|---|---|---|---|
| sonnet, default cap | 6 of 6 | 6 of 6 | 9 of 10 | 10 of 10 |
| sonnet, 80000 | 6 of 6 | 6 of 6 | 9 of 10 | 10 of 10 |
| opus, default cap | 6 of 6 | 6 of 6 | 9 of 10 | 9 of 10 |
| opus, 80000 | 6 of 6 | 6 of 6 | 9 of 10 | 9 of 10 |
| **Pooled** | **24 of 24** | **24 of 24** | **36 of 40** | **38 of 40** |

Both folded pools pass: the first set is 0 runs below baseline (limit 2), and the held-out set is 2 runs above (limit 3 below).

The first set's 6 folded queries were also in the first attempt and were exposed to its 3 tuning rounds; the current `research` description is the last tuned text minus the optimizer clauses. The held-out pool, written by an independent writer, is the clean signal.

The only held-out miss is `research:held-gather-3` ("Research first, no code yet."), and the whole +2 comes from it; its text contains the word "Research". It made no `Skill` call in all 4 before runs and in the 2 opus after runs; the 2 sonnet after runs picked `research`.

## Controls and own queries

| Group | Before | After |
|---|---|---|
| `context-optimizer` own rows (3) | 12 of 12 | 12 of 12 |
| Neighbor controls (7) | 28 of 28 | 28 of 28 |
| Own `research` rows (3) | 10 of 12 | 7 of 12 |

Controls and own rows do not gate (Decision 2 item 2 binds queries aimed at the removed skills). The own-row drop is recorded here because it is a regression on the surviving skill:

- `research:paraphrase` ("Study outside work on prompt caching economics and produce a long write-up...") picked `claude-api` in 2 after runs (sonnet at both caps); 4 of 4 before.
- `research:close` ("Write a 4,000-word analysis of trunk-based development practices...") picked `analyze` in 1 after run (sonnet, default cap); 4 of 4 before.
- `research:verbatim` ("research this topic") made no `Skill` call in 2 runs in each arm (opus at both caps).

All three after-arm misses are on sonnet. A visible cause: the after description drops "external topic", the "3000-5000-word analysis" wording, and the "Not repo search" clause, so a long external write-up has less text to match. `claude-api` is in neither arm (100 skills before, 98 after); the host session lists it outside the arms.

## Cost

| Set | Rows | Summed row seconds | Output tokens | Cache read tokens | Cache creation tokens | Input tokens |
|---|---|---|---|---|---|---|
| First set | 152 | 1,025.5 | 86,782 | 2,416,609 | 1,838,548 | 812 |
| Held-out | 80 | 493.3 | 38,356 | 1,258,372 | 970,194 | 446 |

Each cell ran with `--workers 2`, so wall time is about half the summed row seconds.

## Listing saving

From `scripts/skill_description_budget.py`, main `e38367164` (2026-12-08) against the merged branch head: 548 ListingChars per root, 331 description chars. That is the two removed entries (93 + 14 + 157 for `context-gather`, 93 + 17 + 163 for `context-hub-setup`, 537 together), plus 5 from the shorter `research` description and 6 from the shorter `context-optimizer` description. `.claude/skills` 27,818 to 27,270; `src/claude/skills` 22,622 to 22,074; `src/copilot-cli/skills` 22,322 to 21,774. The saving was the same 548 against `d562b4799`, before `e38367164` merged the `plan` fold.

## Not run, recorded as debt

- Copilot CLI arm (REQ-7) and the shown-versus-name-only split (REQ-5): no harness compares catalogs on Copilot CLI.
- The rendered orchestrator agent still names `context-gather` in its "Graceful degradation" line (`templates/agents/orchestrator.shared.md:308`, `templates/agents/partials/orchestrator-pre-close-sequence.mustache:42`, the eight rendered copies, and the two golden fixtures under `tests/build_scripts/fixtures/agent_templates_b1/expected/`). `evals/agents/orchestrator/` holds a case tree, so `scripts/validation/check_skill_rewrite_evidence.py` gates an edit to the line and needs an agent eval receipt; that eval is outside this fold. The orphan-ref scanner does not read agent files, so no gate reports it.
