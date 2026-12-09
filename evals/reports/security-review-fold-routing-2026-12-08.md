# security-review fold routing eval, 2026-12-08

The fold PR moves `security-scan`, `threat-modeling`, and `codeql-scan` into `security-review`. ADR-131 Decision 2 item 2 requires queries aimed at the removed skills to reach the surviving owner no worse than baseline minus the registered margin. Amendment 2026-12-08 D3 registers the margin for this row: 1 query run in 12, pooled across models and caps. The pass rule was written before any scored run: `security-review-fold-routing-2026-12-08/prereg.md`.

## Method

- Harness: `evals/skill-description-routing/route_cli.py`, one `claude --print` run per query and arm, `Skill` the only tool, 2 workers.
- Before arm: `.claude/skills` at `efdcb043f` (origin/main, 2026-12-08), 97 skills, plus `security-scan`, `threat-modeling`, and `codeql-scan` read from `src/claude/skills/<name>/SKILL.md` at that ref, 100 skills. After arm: the branch at `f70a2e257`, 97 skills. Both arms are in `arms.json`. Two descriptions differ between the arms: `security-review` and `chaos-experiment` (its "use security-review" pointer).
- First set (`queries.json`, 16 queries): the 7 `security-review:{scan,threat,codeql}-*` rows (the 7 removed-skill queries of `evals/skill-description-routing/queries.json`, retargeted), the 2 own `security-review` rows, and 7 neighbor controls (`pre-mortem` close and paraphrase, `review:close`, `pr-quality:paraphrase`, `security-detection:close`, `chaos-experiment:close`, `analyze:paraphrase`). 2 arms, 4 runs (2 models x 2 caps), 128 rows.
- Held-out (`held-out/queries.json`): 6 queries, 2 per removed skill, written after the description froze (`47660386e`) and before any scored run, by the description author. 48 rows.
- Models: `claude-sonnet-5-5`, `claude-opus-5-5`. Every row's `served` equals the requested model. Error rows: 0 of 176.
- Caps: host default, and `--char-budget 80000`.
- Scoring: first `picked` skill, by `score_fold.py` in the report folder. A before-arm row is correct when it picks the removed skill the query aims at; an after-arm row is correct when it picks `security-review`.

## Result

| Run | First set before (7) | First set after (7) | Held-out before (6) | Held-out after (6) |
|---|---|---|---|---|
| sonnet, default cap | 7 | 7 | 6 | 6 |
| sonnet, 80000 | 7 | 7 | 6 | 6 |
| opus, default cap | 7 | 7 | 6 | 5 |
| opus, 80000 | 7 | 7 | 6 | 6 |

| Removed skill | First set before / after | Held-out before / after |
|---|---|---|
| `security-scan` | 12 / 12 of 12 | 8 / 8 of 8 |
| `threat-modeling` | 8 / 8 of 8 | 8 / 7 of 8 |
| `codeql-scan` | 8 / 8 of 8 | 8 / 8 of 8 |

First set pooled: 28 of 28 after, against a baseline of 28 of 28. Held-out pooled: 23 of 24 after, against 24 of 24. Pass condition, in each pool: after >= baseline - 1. Result: PASS in both pools. The held-out miss is `held:threat-2` (multi-tenant upload service threat enumeration), opus at the default cap, which picked no skill.

Controls (not gating): 8 of 9 controls scored 4 of 4 in both arms. `security-review:paraphrase` ("Is this snippet exploitable? Threat-model the change in my current context, no need to dispatch a separate agent.") scored 2 of 4 before and 0 of 4 after; every miss picked no skill. Recorded as a control regression.

## Cost

| File | Rows | Run seconds | Input | Cache read | Cache creation | Output |
|---|---|---|---|---|---|---|
| `default-claude-sonnet-5-5.jsonl` | 32 | 124 | 180 | 463,924 | 383,591 | 8,525 |
| `lifted-claude-sonnet-5-5.jsonl` | 32 | 117 | 176 | 450,896 | 383,467 | 8,754 |
| `default-claude-opus-5-5.jsonl` | 32 | 133 | 172 | 427,398 | 385,987 | 9,317 |
| `lifted-claude-opus-5-5.jsonl` | 32 | 131 | 180 | 466,205 | 386,315 | 8,838 |
| `held-out/default-claude-sonnet-5-5.jsonl` | 12 | 41 | 72 | 164,223 | 144,266 | 2,551 |
| `held-out/lifted-claude-sonnet-5-5.jsonl` | 12 | 42 | 72 | 164,215 | 144,157 | 2,503 |
| `held-out/default-claude-opus-5-5.jsonl` | 12 | 94 | 68 | 152,395 | 144,901 | 7,876 |
| `held-out/lifted-claude-opus-5-5.jsonl` | 12 | 47 | 72 | 165,088 | 145,428 | 2,273 |

## Limits

- Not run: Copilot CLI arm (ADR-131 REQ-7). `route_cli.py` starts `claude --print`, and no Copilot CLI routing harness exists (search recorded in `github-url-intercept-fold-routing-2026-12-08.md`, 2026-12-08).
- Not computed: the skills-shown-with-description versus name-only split (REQ-5). `route_cli.py` records only `listed`, the entry count (115 and 118 across rows).
- Workaround: `extract_arms.py` reads skill names from the after tree only, so it cannot build a before arm that holds a removed skill. The arms came from an inline script that reads each `SKILL.md` with `git show` at each ref, as in PR #8077. `score.py` scores against one `skill` field per query, so scoring ran in `score_fold.py`.
- 7 first-set and 6 held-out queries is a small sample. Both arms scored at or near the ceiling, so the eval can show a drop, not a gain.
- `security-review:scan-verbatim` ("scan for command injection") is a phrase the after-arm description quotes, so that query favors the after arm.
