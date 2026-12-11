# Context fold routing eval, 2026-12-08

Superseded. This is the first attempt, kept as evidence. It failed, and the owner split the row on 2026-12-08: `context-gather` and `context-hub-setup` folded into `research`, and `context-optimizer` kept as its own skill. The admitting report is [`../../context-fold-routing-2026-12-08.md`](../../context-fold-routing-2026-12-08.md). Paths below that name `queries.json`, `held-out/`, or `pilots/` are relative to this `first-attempt/` folder.

The fold PR moves `context-gather`, `context-optimizer`, and `context-hub-setup` into `research` (ADR-131, Amendment 2026-12-08). ADR-131 Decision 2 item 2 requires queries aimed at the removed skills to reach the surviving owner no worse than baseline minus the registered margin. Amendment 2026-12-08 D3 registers that margin: 1 query run in 12, pooled across models and caps. The fold brief adds a cap: if the eval still fails after two description tuning rounds, the PR stays a draft with this report committed.

Verdict: FAIL. The eval failed after two tuning rounds (pilots 2 and 3). A third tune passed the first query set, but the held-out pool written after that tune is 3 runs below baseline, which also fails the margin. The ADR-131 row stays "not admitted".

## Method

- Harness: `evals/skill-description-routing/route_cli.py`, one `claude --print` run per query and arm, `Skill` the only tool, run with `CLAUDE_CONFIG_DIR=$HOME/.claude-hub`. Tallied by the `first` pick: in the before arm a pick of the old skill (`before_skill` in `queries.json`) is the correct baseline route.
- Before arm: every skill frontmatter at `origin/main` `efdcb043f` (2026-12-08), 100 skills, the three old skills included (`listed` 118 in every before row). The arm was read with `git ls-tree` and `git show`, with symlink targets resolved, because `extract_arms.py` omits skills the candidate tree removed.
- After arm: the branch tree, 97 skills (`listed` 115 in every after row). Rebuilt from head `9c78b2a18` after the last body edit: equal to `arms.json` in every key and field.
- The arms differ in more than the three removals and the three changed descriptions (`research`, `skillforge`, `prompt-engineer`). `research`, `steering-matcher`, and `using-serena-symbols` also differ in `metadata` (routing intents and invoker names).
- Models: `claude-sonnet-5-5`, `claude-opus-5-5`. Every row's `served` equals the requested model. Error rows: 0 of 200.
- Caps: host default, and `--char-budget 80000`.
- Queries:
  - First set (`queries.json`, 19): the 9 `context-gather`, `context-optimizer`, and `context-hub-setup` rows of `evals/skill-description-routing/queries.json`, retargeted to `research`; 3 own `research` rows; controls, 7 rows across 5 skills (`skillforge`, `prompt-engineer`, `memory-search`, `skillopt`, `using-serena-symbols`). These rows were exposed to all three tuning rounds.
  - Held-out (`held-out/queries.json`, 6): two per old skill, written after the last tune by the same agent that tuned the description, from the old descriptions. Not an independent author. `research:held-gather-2` is `gather context`, a verbatim trigger in the new description.
- Scoring ran inline from the rows, not through `scripts/eval/` tooling. The tallies below reproduce from the committed `.jsonl` files by counting `first` against `skill` (after) or `before_skill` (before).

## Tuning history

Each pilot used the same arms builder and query set; only the after-arm `research` description changed.

| Round | `research` description in the after arm | Folded pool after | Folded pool before |
|---|---|---|---|
| Pilot 1 (52 of 152 rows, stopped) | "Gather context (memory, Context7, DeepWiki, web) or research a topic into a long analysis; check Serena/Context7 setup; optimize context: skill placement, compress markdown, audit rules." | 11 of 14 | 18 of 18 |
| Pilot 2 (135 of 152 rows), after tune 1 | "Use for \`research this topic\` (long analysis, follow-up issue); \`gather context\` from memory, Context7, DeepWiki, web; \`set up context hub\` (Serena, Context7 MCP); skill placement; compress markdown." | 32 of 36 | 36 of 36 |
| Pilot 3 (152 of 152 rows), after tune 2 | "Research an external topic into a long analysis and issue; gather context (memory, Context7, DeepWiki, web); check Serena/Context7 MCP prerequisites, list installs; skill placement; compress markdown." | 29 of 36 | 36 of 36 |
| Formal, after tune 3 | "Use for \`research this topic\` (analysis, issue); \`gather context\` (memory, Context7, DeepWiki, web); \`set up context hub\`, Serena/Context7 MCP prerequisites; skill placement; compress markdown." | 36 of 36 | 36 of 36 |

Pilot 1 also sent 0 of 3 own `research` queries to `research` after (3 of 3 before), which drove tune 1. Pilot 2 is 4 runs below baseline and pilot 3 is 7 below, against a 3-run margin in 36. Rows: `pilots/pilot1` to `pilots/pilot3`.

## Formal result (description after tune 3)

| Run | First set, folded, before | First set, folded, after | Held-out, before | Held-out, after |
|---|---|---|---|---|
| sonnet, default cap | 9 of 9 | 9 of 9 | 6 of 6 | 4 of 6 |
| sonnet, 80000 | 9 of 9 | 9 of 9 | 5 of 6 | 4 of 6 |
| opus, default cap | 9 of 9 | 9 of 9 | 6 of 6 | 6 of 6 |
| opus, 80000 | 9 of 9 | 9 of 9 | 6 of 6 | 6 of 6 |
| **Pooled** | **36 of 36** | **36 of 36** | **23 of 24** | **20 of 24** |

The held-out pool is 3 runs below baseline. The margin is 2 runs in 24 read proportionally (as the `metrics` row read it) and 1 run read flat (as the `reflect` row read it). Both readings fail.

Held-out misses, all on sonnet:

- `research:held-gather-1` ("What do we already know about the hook timeout handling? Pull our notes and the relevant library docs") picked `memory-search` after, at both caps. Before, it picked `context-gather` at the default cap and `memory-search` at 80000.
- `research:held-opt-1` ("Should this 300-line rules file be always-on context or loaded on demand? Classify it.") made no `Skill` call after, at both caps. Before, it picked `context-optimizer` at both caps.

## Controls and own queries

| Group | Before | After |
|---|---|---|
| Controls (7 rows) | 28 of 28 | 28 of 28 |
| Own `research` rows (3) | 9 of 12 | 8 of 12 |

Own-row misses: `research:verbatim` ("research this topic") made no `Skill` call in 3 before runs and 1 after run; `research:paraphrase` picked `claude-api` in 2 after runs; `research:close` made no `Skill` call in 1 after run. Controls and own rows do not gate.

## Listing saving

From `scripts/skill_description_budget.py`, main `efdcb043f` against this branch: 851 ListingChars per root (846 from the three removed entries, plus 18 from the shorter `skillforge` and `prompt-engineer` descriptions, minus 13 from the longer `research` description), 524 description chars. `src/copilot-cli/skills` 23,133 to 22,282.

## Not run, recorded as debt

- Copilot CLI arm (REQ-7) and the shown-versus-name-only split (REQ-5): no harness compares catalogs on Copilot CLI.
- The rendered orchestrator agent still names `context-gather` in its "Graceful degradation" line (`templates/agents/orchestrator.shared.md:308`, `templates/agents/partials/orchestrator-pre-close-sequence.mustache:42`, and the six rendered copies). Changing it fires the ADR-127 agent gate, which needs an agent eval receipt; that is outside this fold. The orphan-ref scanner does not read agent files, so no gate reports it.
