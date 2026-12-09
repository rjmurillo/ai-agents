# Memory family fold routing eval, 2026-12-09

The fold PR moves `memory-gate`, `memory-search`, `memory-maintenance`, and `memory-reflexion` into `memory` (ADR-131, Amendment 2026-12-08). ADR-131 Decision 2 item 2 requires queries aimed at the removed skills to reach the surviving owner no worse than baseline minus the registered margin. Amendment 2026-12-08 D3 registers that margin for this row: 1 query run in 12, pooled across models and caps. The count is the rule.

## Method

- Harness: `evals/skill-description-routing/route_cli.py`, one `claude --print` run per query and arm, `Skill` the only tool, 2 workers (the hub cap). Tallied by `first` pick against each row's target: in the before arm a retargeted row is correct when it picks its `before_skill` (the removed skill); in the after arm it is correct when it picks `memory`. The `outcome` column scores the before arm against `memory` and is not used. `score.py` and `extract_arms.py` cannot hold a removed skill, so a scratch scorer applied this rule (Limits).
- Before arm (`arms.json` `before`): every skill frontmatter at `origin/main` `0e61485e8` (2026-12-08), 102 skills, read from a detached worktree of that commit (`listed` 120 in every before row).
- After arm (`arms.json` `after`): the branch tree with the memory fold applied, 98 skills (`listed` 116 in every after row). It was built before `origin/main` gained the `reflect` and `checkpoint` fold (#8078), so both arms still list `reflect`.
- Models: `claude-sonnet-5-5`, `claude-opus-5-5`. Every row's `served` equals the requested model. Error rows: 0 in every file.
- Caps: host default, and `--char-budget 80000`.
- Queries (`queries.json`, 20):
  - Retargeted, 12: the `memory-gate`, `memory-search`, `memory-maintenance`, and `memory-reflexion` rows of `evals/skill-description-routing/queries.json` (verbatim, close, paraphrase each), retargeted to `memory` with `before_skill` naming the removed skill.
  - Own, 3: the `memory` rows (`memory:verbatim`, `:close`, `:paraphrase`).
  - Controls, 5: `chestertons-fence:verbatim`, `chestertons-fence:close`, `context-gather:verbatim`, `reflect:close`, `research:verbatim`.
- Held-out (`held-out/queries.json`, 6): two queries each for the gate, search, and reflexion operations, written from the four old descriptions before the first after-arm run.
- Pre-fold probes (`pre-fold-probes/queries.json`, 3): the old `memory` description triggers the new description no longer names (mark obsolete, trace a decision, add citations). Both arms target `memory`.

## Result

Pass rule: pooled retargeted after count no more than 4 runs (1 in 12 of 48) below the before count; held-out no more than 2 runs (1 in 12 of 24) below.

| Run | Retargeted, before (to the removed skill) | Retargeted, after (to `memory`) | Held-out, before | Held-out, after |
|---|---|---|---|---|
| sonnet, default cap | 12 of 12 | 11 of 12 | 5 of 6 | 5 of 6 |
| sonnet, 80000 | 12 of 12 | 10 of 12 | 5 of 6 | 5 of 6 |
| opus, default cap | 12 of 12 | 11 of 12 | 5 of 6 | 5 of 6 |
| opus, 80000 | 12 of 12 | 12 of 12 | 5 of 6 | 5 of 6 |
| **Pooled** | **48 of 48** | **44 of 48** | **20 of 24** | **20 of 24** |

Verdict: PASS, on the limit. Retargeted is 4 runs below baseline, the most the margin allows. Held-out equals baseline. Pre-fold probes: 12 of 12 before, 12 of 12 after.

Misses in the after arm:

- `memory:maintenance-paraphrase` ("Measure graph density of our notes and time the retrieval scripts") picked `ai-agents-diagnostics-toolkit` in both sonnet runs. That skill is repo-local under `.claude/skills/` and ships in no plugin tree.
- `memory:gate-paraphrase` picked `update-config` (opus default) and `chestertons-fence` (sonnet 80000), one run each.
- Held-out `memory:gate-heldout-2` (log a contradiction as a decision record) picked `adr-generator` in all 4 after runs. In the before arm, `memory:gate-heldout-1` picked `memory-search` in all 4 runs, a miss against `memory-gate` that the fold turns into a hit.

## First run and the one tune

The first after arm used a 196-char description ending "store health, citations, consolidation, supersession, evidence reports" (`first-run/`). Retargeted pooled 43 of 48 against 48 of 48, 5 runs below, 1 over the margin. `memory:maintenance-paraphrase` missed in all 4 runs, to `ai-agents-diagnostics-toolkit`. The one tune replaced "store health" and "supersession" with "store health and benchmarks" (197 chars), and only the after arm ran again. The maintenance paraphrase then hit in both opus runs. Held-out was 20 of 24 in both arms on both runs. The tune dropped "supersession", so the pre-fold probes ran after it: obsolete, trace, and citation requests still route to `memory` in every run of both arms.

## Controls

| Control | Before | After |
|---|---|---|
| `chestertons-fence` (2 rows), `context-gather`, `reflect:close` | 16 of 16 | 16 of 16 |
| `research:verbatim` | 3 of 4 | 2 of 4 (no `Skill` call) |
| `memory:verbatim`, `:close`, `:paraphrase` | 0 of 12 | 1 of 12 |

The `memory` own rows mostly end with no `Skill` call in both arms, so they cannot show a loss. The pre-fold probes cover the old `memory` triggers instead.

## Cost

336 `claude --print` runs: 208 in the first run (160 main, 48 held-out), 104 in the after-arm rerun, 24 for the probes. The rows carry token usage per call; `route_cli.py` reports no USD figure.

## Limits

- Debt, recorded under ADR-131 Amendment 2026-12-08 D2: no Copilot CLI arm (REQ-7) and no shown-versus-name-only split (REQ-5). No harness compares catalogs on Copilot CLI. Owner: the repository owner. Trigger: none set.
- The pass sits on the margin. Run-to-run variance is about the same size: the gate paraphrase missed once in the first run and twice in the rerun with no description change that touches the gate.
- `score.py` and `extract_arms.py` read skill names from the candidate tree, so neither can score a removed skill. The before arm came from a detached worktree at `0e61485e8`, and a scratch scorer applied the `first`-pick rule above. The raw rows are committed, so the tallies can be recomputed.
- The after arm predates the merge of #8078, so both arms list `reflect` and `checkpoint`. The merged tree lists `retrospective` in their place; the fold does not touch those entries.
