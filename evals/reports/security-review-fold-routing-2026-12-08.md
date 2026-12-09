# security-review fold routing eval, 2026-12-08

The fold PR moves `threat-modeling` and `codeql-scan` into `security-review`. `security-scan` stays its own skill: the eval-gated `security` agent reads `skills/security-scan/references/`, and the ADR-127 agent evidence gate refuses an agent edit without run receipts. ADR-131 Decision 2 item 2 requires queries aimed at the removed skills to reach the surviving owner no worse than baseline minus the registered margin. Amendment 2026-12-08 D3 registers the margin for this row: 1 query run in 12, applied per pool without scaling. The pass rule, two tuning rounds, and a gate-compliance rerun were each written before the runs they govern: `security-review-fold-routing-2026-12-08/prereg.md`.

Result: FAIL on the shipped description. Round 2 passed (pools A and D each 15 of 16 against 16 of 16). Its description then failed the pre-PR `Skill SKIP Clause Routing` gate, so round 3 changed the wording to a well-formed SKIP route and re-ran. Round 3 failed pool A: 14 of 16 against 16 of 16. Pools C, D, and the fresh pool E each scored 16 of 16. The brief allows two tuning rounds, so the PR opens as draft.

## Method

- Harness: `evals/skill-description-routing/route_cli.py`, one `claude --print` run per query and arm, `Skill` the only tool, 2 workers, `CLAUDE_CONFIG_DIR=$HOME/.claude-hub`.
- Rounds 0 to 2, before arm: `.claude/skills` at `d562b4799` (origin/main, 2026-12-09) plus `threat-modeling` and `codeql-scan` read from `src/claude/skills/<name>/SKILL.md` at that ref, 100 skills; after arm: the branch at the round commit, 98 skills.
- Round 3, before arm: `.claude/skills` at `e38367164` (origin/main after the `plan` fold, 2026-12-09) plus the two removed skills read from `d562b4799`, 97 skills; after arm: the branch at `7c3ccdcf1`, 95 skills. The branch merged `e38367164` between rounds 2 and 3, so a `d562b4799` base would have differed from the after arm in the `plan` family.
- After `7c3ccdcf1` the branch changed only the `security-review` body and one script, so its frontmatter, which is all the arms carry, is byte-identical at the branch head. The branch then merged origin/main `0f422dfe0` (the `technical-writing` fold, #8082). Both round 3 arms predate that merge: they still list `doc-accuracy`, `codebase-documenter`, `api-doc-authoring`, `prose-self-check`, and `fix-markdown-fences`, and the older `technical-writing` description. So the round 3 catalog differs from the head in those documentation skills only. The `security-review`, `security-scan`, and `chaos-experiment` entries match the head. No round ran on the merged head.
- In every round, two descriptions differ between the arms: `security-review` and `chaos-experiment` (its "use security-review" pointer). `arms.json` holds the round 3 arms; `round-0/`, `round-1/`, and `round-2/` hold the earlier arms and rows.
- Pool A, first set (`queries.json`, 16 queries): 4 queries aimed at the removed skills (2 `threat-*`, 2 `codeql-*`, retargeted to `security-review`), 3 `security-scan` controls, 2 own `security-review` queries, 7 neighbor controls. 2 arms x 4 runs (2 models x 2 caps) = 128 rows per round.
- Held-out pools, each 4 aimed queries plus `security-scan` controls: B (`held-out/`, scored by an earlier three-skill run, gating in round 0), C (`held-out-2/`, gating in round 1), D (`held-out-3/`, gating in round 2), E (`held-out-4/`, written before round 3, gating in round 3 with A and D).
- All held-out queries were written by the description author.
- Models: `claude-sonnet-5-5`, `claude-opus-5-5`. Every row's `served` equals the requested model. Caps: host default, and `--char-budget 80000`.
- Scoring: first `picked` skill, by `score_fold.py`. A before-arm row is correct when it picks the removed skill the query aims at; an after-arm row is correct when it picks `security-review`. Pass: after count >= baseline count - 1 in each gating pool.

## Result

| Round | After-arm commit | `security-review` description (chars) | Pool A | Pool B | Pool C | Pool D | Pool E | Verdict |
|---|---|---|---|---|---|---|---|---|
| 0 | `5dc3b158b` | 187 | 15/16 vs 16/16 | 14/16 vs 16/16, gating | not written | not written | not written | FAIL (B) |
| 1 | `1a721f580` | 191 | 15/16 vs 16/16 | 16/16 vs 16/16 | 13/16 vs 16/16, gating | not written | not written | FAIL (C) |
| 2 | `bd434b8ce` | 191 | 15/16 vs 16/16 | not run | 16/16 vs 16/16 | 15/16 vs 16/16, gating | not written | PASS |
| 3 | `7c3ccdcf1` | 190 | 14/16 vs 16/16 | not run | 16/16 vs 16/16 | 16/16 vs 16/16, gating | 16/16 vs 16/16, gating | FAIL (A) |

Each cell is after-arm runs that pick `security-review` against before-arm runs that pick the removed skill.

Descriptions:

- Round 2: "Diff or design security review: CWE/CVE verdict, STRIDE threat model and mitigations, run CodeQL static analysis to SARIF. Use for a sensitive edit. Not command injection (use security-scan)."
- Round 3, shipped: "Diff or design security review: CWE/CVE verdict, STRIDE threat model, mitigations, run CodeQL static analysis to SARIF. Sensitive edits. Do NOT use for command injection (use security-scan)." It is 190 chars, +18 over the 172 at `d562b4799` (2026-12-09).

Per removed skill, after-arm misses:

| Round | Pool | `threat-modeling` before / after | `codeql-scan` before / after | Misses (after arm) |
|---|---|---|---|---|
| 2 | A | 8 / 7 | 8 / 8 | `security-review:threat-paraphrase`, sonnet, 80000, no skill |
| 2 | D | 8 / 7 | 8 / 8 | `held3:threat-2`, sonnet, 80000, no skill |
| 3 | A | 8 / 6 | 8 / 8 | `security-review:threat-paraphrase`, sonnet, default and 80000, no skill |
| 3 | C, D, E | 8 / 8 each | 8 / 8 each | none |

`security-review:threat-paraphrase` is "Using the OWASP four questions, what can go wrong in our token-exchange architecture, and how do we mitigate and prioritize?" Sonnet picks no skill for it in the after arm: 1 of 2 runs in round 2, 2 of 2 in round 3.

Tuning:

- Round 0 to 1: both pool B misses were `held:threat-2` on opus with no skill picked. The round 0 description opened with "Diff security review", which framed design-stage threat work out of scope. Round 1 names "a diff or design".
- Round 1 to 2: the three pool C misses were CodeQL queries. Round 2 adds a run verb and "static analysis", which the removed `codeql-scan` description carried.
- Round 2 to 3: not tuning. `scripts/validation/check_skill_skip_clauses.py` requires the "Do NOT use ... (use X)" form, and the description cap is 200 chars, so "Use for a sensitive edit." became "Sensitive edits." and "and mitigations" became ", mitigations".

## Controls, round 3

| Control | Before | After |
|---|---|---|
| `security-scan` verbatim, close, paraphrase | 4/4 each | 4/4 each |
| `held2:ctrl-scan-1`, `held3:ctrl-scan-1`, `held4:ctrl-scan-1` (`security-scan`) | 4/4 each | 4/4 each |
| 7 neighbor controls | 4/4 each | 4/4 each |
| `security-review:close` | 4/4 | 4/4 |
| `security-review:paraphrase` | 2/4 | 0/4 |

The own query `security-review:paraphrase` ("Is this snippet exploitable? Threat-model the change in my current context, no need to dispatch a separate agent.") is not gating by the pass rule. It was 0 of 4 after in rounds 0, 1, and 3, and 1 of 4 in round 2; every miss picks no skill.

## Cost

| Round | Files | Rows | Error rows | Run seconds | Input | Cache read | Cache creation | Output |
|---|---|---|---|---|---|---|---|---|
| 0 | 8 | 176 | 0 | 902 | 986 | 2,434,970 | 2,121,826 | 57,631 |
| 1 | 12 | 216 | 0 | 853 | 1,242 | 3,049,159 | 2,609,651 | 56,746 |
| 2 | 12 | 208 | 0 | 828 | 1,196 | 2,925,870 | 2,516,425 | 56,831 |
| 3 | 16 | 248 | 0 | 1,118 | 1,416 | 3,365,328 | 2,951,126 | 63,858 |

Run seconds sum the per-row `seconds` field. Token counts are in tokens, summed from each row's `usage`.

## Limits

- The held-out queries were written by the description author, not by an independent writer.
- Pool E is the only pool that was fresh in the round it gated after round 2; pools A to D were each scored before a later change.
- Every gating miss in rounds 2 and 3 is a `threat-modeling` query on sonnet with no skill picked. `codeql-scan` routing held at 8 of 8 in every gating pool of rounds 2 and 3.
- Not run: the Copilot CLI arm (ADR-131 REQ-7) and the shown-versus-name-only split (REQ-5). No harness exists for either. Both are debt.
- Two models and two caps only. Rows from a three-skill run before this fold changed (`b9cf4b008`) are not scored here.
