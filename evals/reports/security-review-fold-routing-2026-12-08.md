# security-review fold routing eval, 2026-12-08

The fold PR moves `threat-modeling` and `codeql-scan` into `security-review`. `security-scan` stays its own skill: the eval-gated `security` agent reads `skills/security-scan/references/`, and the ADR-127 agent evidence gate refuses an agent edit without run receipts. ADR-131 Decision 2 item 2 requires queries aimed at the removed skills to reach the surviving owner no worse than baseline minus the registered margin. Amendment 2026-12-08 D3 registers the margin for this row: 1 query run in 12, applied per pool without scaling. The pass rule and both tuning rounds were written before the runs they govern: `security-review-fold-routing-2026-12-08/prereg.md`.

Result: PASS at round 2, the last tuning round the brief allows. Gating pools A and D each scored 15 of 16 after against 16 of 16 before.

## Method

- Harness: `evals/skill-description-routing/route_cli.py`, one `claude --print` run per query and arm, `Skill` the only tool, 2 workers, `CLAUDE_CONFIG_DIR=$HOME/.claude-hub`.
- Before arm: `.claude/skills` at `d562b4799` (origin/main, 2026-12-09) plus `threat-modeling` and `codeql-scan` read from `src/claude/skills/<name>/SKILL.md` at that ref, 100 skills. After arm: the branch at the round commit, 98 skills. `arms.json` holds the round 2 arms; `round-0/arms.json` and `round-1/arms.json` hold the earlier ones. Two descriptions differ between the arms: `security-review` and `chaos-experiment` (its "use security-review" pointer).
- Pool A, first set (`queries.json`, 16 queries): 4 queries aimed at the removed skills (2 `threat-*`, 2 `codeql-*`, retargeted to `security-review`), 3 `security-scan` controls, 2 own `security-review` queries, 7 neighbor controls. 2 arms x 4 runs (2 models x 2 caps) = 128 rows per round.
- Pool B (`held-out/queries.json`): 4 aimed queries and 2 `security-scan` controls. Not fresh: an earlier three-skill run scored them. Gating in round 0 only.
- Pool C (`held-out-2/queries.json`): 4 aimed queries and 1 `security-scan` control, written before round 1. Gating in round 1 only.
- Pool D (`held-out-3/queries.json`): 4 aimed queries and 1 `security-scan` control, written before round 2 after its description froze. Gating in round 2.
- All held-out queries were written by the description author.
- Models: `claude-sonnet-5-5`, `claude-opus-5-5`. Every row's `served` equals the requested model. Caps: host default, and `--char-budget 80000`.
- Scoring: first `picked` skill, by `score_fold.py`. A before-arm row is correct when it picks the removed skill the query aims at; an after-arm row is correct when it picks `security-review`. Pass: after count >= baseline count - 1 in each gating pool.

## Result

| Round | After-arm commit | `security-review` description (chars) | Pool A | Pool B | Pool C | Pool D | Verdict |
|---|---|---|---|---|---|---|---|
| 0 | `5dc3b158b` | 187 | 15/16 vs 16/16 | 14/16 vs 16/16, gating | not written | not written | FAIL (B) |
| 1 | `1a721f580` | 191 | 15/16 vs 16/16 | 16/16 vs 16/16, reported | 13/16 vs 16/16, gating | not written | FAIL (C) |
| 2 | `bd434b8ce` | 191 | 15/16 vs 16/16 | not run | 16/16 vs 16/16, reported | 15/16 vs 16/16, gating | PASS |

Each cell is after-arm runs that pick `security-review` against before-arm runs that pick the removed skill.

Round 2 description: "Diff or design security review: CWE/CVE verdict, STRIDE threat model and mitigations, run CodeQL static analysis to SARIF. Use for a sensitive edit. Not command injection (use security-scan)." It is 191 chars, +19 over the 172 at `d562b4799` (2026-12-09).

Round 2 detail, per removed skill:

| Pool | `threat-modeling` before / after | `codeql-scan` before / after | Misses (after arm) |
|---|---|---|---|
| A | 8 / 7 | 8 / 8 | `security-review:threat-paraphrase`, sonnet, 80000, no skill |
| C | 8 / 8 | 8 / 8 | none |
| D | 8 / 7 | 8 / 8 | `held3:threat-2`, sonnet, 80000, no skill |

Tuning:

- Round 0 to 1: both pool B misses were `held:threat-2` on opus with no skill picked. The round 0 description opened with "Diff security review", which framed design-stage threat work out of scope. Round 1 names "a diff or design".
- Round 1 to 2: the three pool C misses were CodeQL queries (`held2:codeql-1` on opus picked `autoplan` once and no skill once; `held2:codeql-2` on sonnet at 80000 picked no skill). Round 2 adds a run verb and "static analysis", which the removed `codeql-scan` description carried.

## Controls, round 2

| Control | Before | After |
|---|---|---|
| `security-scan` verbatim, close, paraphrase | 4/4 each | 4/4 each |
| `held2:ctrl-scan-1`, `held3:ctrl-scan-1` (`security-scan`) | 4/4 each | 4/4 each |
| 7 neighbor controls | 4/4 each | 4/4 each |
| `security-review:close` | 4/4 | 4/4 |
| `security-review:paraphrase` | 2/4 | 1/4 |

The own query `security-review:paraphrase` ("Is this snippet exploitable? Threat-model the change in my current context, no need to dispatch a separate agent.") is not gating by the pass rule. It fell from 2 of 4 to 1 of 4 (0 of 4 in rounds 0 and 1); every miss picks no skill.

## Cost

| Round | Files | Rows | Error rows | Run seconds | Input | Cache read | Cache creation | Output |
|---|---|---|---|---|---|---|---|---|
| 0 | 8 | 176 | 0 | 902 | 986 | 2,434,970 | 2,121,826 | 57,631 |
| 1 | 12 | 216 | 0 | 853 | 1,242 | 3,049,159 | 2,609,651 | 56,746 |
| 2 | 12 | 208 | 0 | 828 | 1,196 | 2,925,870 | 2,516,425 | 56,831 |

Run seconds sum the per-row `seconds` field. Token counts are in tokens, summed from each row's `usage`.

## Limits

- The held-out queries were written by the description author, not by an independent writer.
- Pool D is the only pool that was fresh in the round it gated; pools A, B, and C were each scored before a later tuning change.
- Not run: the Copilot CLI arm (ADR-131 REQ-7) and the shown-versus-name-only split (REQ-5). No harness exists for either. Both are debt.
- Two models and two caps only. Rows from a three-skill run before this fold changed (`b9cf4b008`) are not scored here.
