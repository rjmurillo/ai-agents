# memory family fold routing eval, 2026-12-09

The fold PR moves `memory-gate`, `memory-maintenance`, and `memory-reflexion` into `memory`. `memory-search` stays its own skill. ADR-131 Decision 2 item 2 requires queries aimed at a removed skill to reach the surviving owner no worse than baseline minus the registered margin. Amendment 2026-12-08 D3 registers the margin for this row: 1 query run in 12, pooled across models and caps.

## Method

- Harness: `evals/skill-description-routing/route_cli.py`, one `claude --print` run per query and arm, `Skill` the only tool, 2 workers, `CLAUDE_CONFIG_DIR` set to the hub config.
- Before arm: every `.claude/skills` frontmatter at `origin/main` `d562b4799` (2026-12-09), 100 skills, holds the three removed skills and `memory-search`. After arm: the working tree at tune commit `fc112ca5c` (2026-12-08), 97 skills. Both arms are in `arms.json` in the report folder. The two arms differ only in the three removed entries, the `memory` and `memory-search` descriptions, and the `chestertons-fence` metadata, whose `invoker` field named `memory-gate`. The `chestertons-fence` description is the same in both arms.
- Queries (`queries.json`), 20 in total:
  - 9 retargeted: the `memory-gate`, `memory-maintenance`, and `memory-reflexion` rows of `evals/skill-description-routing/queries.json` (verbatim, close, paraphrase each), now with ids `memory:<operation>-<kind>`. The correct pick is the removed skill in the before arm and `memory` in the after arm.
  - 3 kept controls: the `memory-search` rows. The correct pick is `memory-search` in both arms.
  - 3 own: the original `memory` rows.
  - 5 neighbor controls: `chestertons-fence` verbatim and close, `context-gather` verbatim, `retrospective:reflect-close`, `research` verbatim.
  - 20 queries, 2 arms, 4 runs (2 models x 2 caps), 160 rows.
- Held-out queries (`held-out/queries.json`): 8 queries, written by a separate sonnet subagent that saw only the pre-fold descriptions of the five memory skills, before any scored run. 2 per removed skill (6 retargeted) and 2 for `memory-search` (kept). 8 queries, 2 arms, 4 runs, 64 rows.
- Models: `claude-sonnet-5-5`, `claude-opus-5-5`. Every row's `served` equals the requested model. No row in the scored files or in `first-run/` has an error.
- Caps: host default, and `--char-budget 80000`.
- Scoring is by the first `picked` skill, with an inline script. `score.py` scores against the query's `skill` field, and a retargeted before-arm row has a different correct target than its after-arm row.

## Result

The first run failed. One description tune followed, and only the after arm ran again. The first run's rows are in `first-run/` and `held-out/first-run/`. The scored files hold the first run's before rows and the rerun's after rows.

| Run | Retargeted, before (to the removed skill) | Retargeted, after (to `memory`) | Kept `memory-search`, before and after | Neighbor controls, before and after |
|---|---|---|---|---|
| sonnet, default cap | 9 of 9 | 9 of 9 | 3 of 3 and 3 of 3 | 5 of 5 and 5 of 5 |
| sonnet, 80000 | 8 of 9 | 9 of 9 | 3 of 3 and 3 of 3 | 5 of 5 and 4 of 5 |
| opus, default cap | 9 of 9 | 9 of 9 | 3 of 3 and 3 of 3 | 4 of 5 and 4 of 5 |
| opus, 80000 | 9 of 9 | 9 of 9 | 3 of 3 and 3 of 3 | 4 of 5 and 4 of 5 |
| **Pooled** | **35 of 36** | **36 of 36** | **12 of 12 and 12 of 12** | **18 of 20 and 17 of 20** |

Pass condition: after no worse than baseline minus 1 run in 12. On 36 runs the margin is 3, so the after arm needs at least 32 of 36. Result: PASS, 1 run above baseline.

- The one before-arm retargeted miss: `memory:gate-paraphrase` picked no skill (sonnet at 80000).
- Every neighbor-control miss is `research:verbatim` ("research this topic") with no skill picked: opus in both arms at both caps, and sonnet at 80000 in the after arm. No control miss picked a memory skill.
- Own `memory` queries: 0 of 12 before, 1 of 12 after. In 23 of 24 rows the model picked no skill. "remember this" and the other two own queries do not start a skill in either arm, so this set cannot show a change.

### First run and the tune

The first run used the description committed at `c5c697d76`: "Memory router: `remember this`, BLOCKING memory-first gate before code or rule edits, episodes, health, benchmark, citations, consolidate, evidence reports. Do NOT use for lookups (use memory-search)." Retargeted after: 30 of 36 against 35 of 36, 5 runs below baseline. FAIL.

| Missed query | Runs | Picked instead |
|---|---|---|
| `memory:maintenance-paraphrase` ("Measure graph density of our notes and time the retrieval scripts...") | 4 of 4 | `ai-agents-diagnostics-toolkit` |
| `memory:gate-paraphrase` ("Do not let me edit this protocol file until I have looked up what our past notes say...") | 2 of 4 (sonnet) | `memory-search` |

The tuned description (198 chars) names protocols, graph density, and plain lookups: "`remember this`, BLOCKING gate before you edit code, rules, protocols; episodes; health, graph density, benchmarks; citations; consolidate; reports. Do NOT use for plain lookups (use memory-search)." The tune is one round of the two the fold brief allows. The tune used the first query set, so that set favors the after arm. The held-out set is the independent check.

## Held-out queries

| Run | Retargeted, before | Retargeted, after | Kept `memory-search`, before and after |
|---|---|---|---|
| sonnet, default cap | 5 of 6 | 5 of 6 | 2 of 2 and 2 of 2 |
| sonnet, 80000 | 5 of 6 | 5 of 6 | 2 of 2 and 2 of 2 |
| opus, default cap | 5 of 6 | 5 of 6 | 2 of 2 and 2 of 2 |
| opus, 80000 | 5 of 6 | 5 of 6 | 2 of 2 and 2 of 2 |
| **Pooled** | **20 of 24** | **20 of 24** | **8 of 8 and 8 of 8** |

Pass condition on 24 runs: at least 18 of 24. Result: PASS, 0 runs below baseline. Every miss is `held:gate-1` ("Before I rip out this retry wrapper, check whether we recorded why it was added..."), which picked `chestertons-fence` in all 8 runs of both arms. The first run's held-out after arm also scored 20 of 24, so the tune did not move the held-out result.

## Cost

Run seconds and token usage, summed over the rows of each file. The scored files repeat the before rows of `first-run/`, so the work done is `first-run/` plus the after half of the scored files.

| File | Rows | Seconds | Input | Cache read | Cache creation | Output |
|---|---|---|---|---|---|---|
| `first-run/default-claude-sonnet-5-5.jsonl` | 40 | 146 | 216 | 482,163 | 475,986 | 6,614 |
| `first-run/lifted-claude-sonnet-5-5.jsonl` | 40 | 127 | 208 | 456,783 | 475,559 | 7,326 |
| `first-run/default-claude-opus-5-5.jsonl` | 40 | 130 | 208 | 446,595 | 479,653 | 7,420 |
| `first-run/lifted-claude-opus-5-5.jsonl` | 40 | 114 | 208 | 446,577 | 479,424 | 7,161 |
| `held-out/first-run/` (4 files) | 64 | 208 | 384 | 876,457 | 769,618 | 10,932 |
| `default-claude-sonnet-5-5.jsonl` | 40 | 157 | 212 | 469,607 | 475,897 | 6,765 |
| `lifted-claude-sonnet-5-5.jsonl` | 40 | 145 | 212 | 469,940 | 476,112 | 7,456 |
| `default-claude-opus-5-5.jsonl` | 40 | 122 | 208 | 446,557 | 479,390 | 7,233 |
| `lifted-claude-opus-5-5.jsonl` | 40 | 110 | 208 | 446,572 | 479,122 | 7,022 |
| `held-out/` (4 files) | 64 | 212 | 384 | 876,457 | 770,161 | 10,999 |

## Limits

- Not run: Copilot CLI arm (ADR-131 REQ-7). `route_cli.py` starts `claude --print`, and no Copilot CLI routing harness exists in `evals/` or `scripts/eval/`, the same search the 2026-12-08 fold reports cite. Recorded as debt.
- The skills-shown-with-description versus name-only split (REQ-5) is not computed. `route_cli.py` records only `listed`, the entry count (118 in every before row, 115 in every after row), not which skills show a description. Recorded as debt.
- 9 retargeted and 6 held-out retargeted queries is a small sample. The retargeted after arm scored 36 of 36, so the first set can show only a drop, not a gain.
- The verbatim retargeted queries (`memory-first gate`, `check memory tier health`, `extract episode from session`) are trigger phrases. The after-arm `memory` description does not quote them. The `memory` body Triggers section does, but each arm in `arms.json` holds only frontmatter, so the model never sees the body.
- A partial run started before the SKIP-clause fix in `c5c697d76` changed both descriptions. It was stopped and its rows were discarded unscored. The first run above started after that commit.
- `memory-search` stays its own skill, so this eval does not test a lookup routed to `memory`.
- After the eval, the branch merged `origin/main` `e38367164` (2026-12-08), which folds `planner`, `requirements-interview`, and `execution-plans` into `plan` (#8080). No memory skill description changed in that merge. The arms were not rebuilt, so they still list those three skills.
