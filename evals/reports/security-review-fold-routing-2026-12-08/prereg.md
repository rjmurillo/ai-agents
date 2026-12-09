# Pass rule record

Written 2026-12-09T04:03:03Z, before any scored run of this version, at head `5dc3b158b`. Times are UTC. Lines below are appended at each step, before the run they govern.

This record replaces the pass rule of the first run (written 2026-12-09T03:25:12Z at `f70a2e257`, rows committed in `b9cf4b008`). That run scored a three-skill fold. The fold changed after it: the eval-gated `security` agent reads `skills/security-scan/references/`, and the ADR-127 agent evidence gate refuses an agent edit without run receipts, so `security-scan` stays its own skill. Only `threat-modeling` and `codeql-scan` fold into `security-review`.

- Arms: before is `.claude/skills` at `d562b4799` (origin/main, 2026-12-09) plus `threat-modeling` and `codeql-scan` from that ref, 100 skills. After is the branch at `5dc3b158b`, 98 skills. `arms.json` holds both.
- Pool A, first set: the 4 queries in `queries.json` aimed at the removed skills (2 `threat-modeling`, 2 `codeql-scan`, retargeted to `security-review`), 4 runs each (2 models x 2 caps) = 16 runs.
- Pool B, held-out: the 4 `held:threat-*` and `held:codeql-*` queries in `held-out/queries.json`. They are not fresh: the first run scored them, and `held:threat-2` missed once there (opus, default cap). The `security-review` description changed after that run only by removing the CWE-78 scan and adding "Do NOT use for command injection scans (use security-scan)"; its threat model and CodeQL wording is the same.
- Baseline count: before-arm runs whose first pick is the removed skill the query aims at (`threat-*` to `threat-modeling`, `codeql-*` to `codeql-scan`).
- After count: after-arm runs whose first pick is `security-review`.
- Admit only if, in each pool separately, after count >= baseline count - 1 (ADR-131 Amendment 2026-12-08 D3, 1 query run in 12, applied without scaling to the pool size).
- Also reported, per removed skill: before and after counts.
- Not gating, reported: the 3 `security-scan` queries and the 2 `held:scan-*` queries, now controls that must reach `security-scan` in both arms; the 2 own `security-review` queries; 7 neighbor controls (`pre-mortem` x2, `review` x3, `chaos-experiment`, `analyze`). A control regression is reported.
- Models `claude-sonnet-5-5` and `claude-opus-5-5`; caps: host default and `--char-budget 80000`.

## Tuning round 1, appended 2026-12-09T04:12:29Z, before any scored run of round 1

- Round 0 result at `5dc3b158b`: pool A 15 of 16 after against 16 of 16 (PASS); pool B 14 of 16 after against 16 of 16 (FAIL). Both pool B misses are `held:threat-2` on opus (default cap and 80000), no skill picked. The description read "Diff security review", which frames a design-stage threat enumeration out of scope.
- Change: the `security-review` description becomes "Security review of a diff or design: CWE/CVE verdict, STRIDE threats and mitigations, CodeQL SARIF scan. Use for a sensitive edit or \"threat model\". Not command injection (use security-scan)." (191 chars, +19 from 172).
- Pool B tuned the description, so it stops gating. It is rerun and reported.
- Pool C, fresh held-out: the 4 `held2:threat-*` and `held2:codeql-*` queries in `held-out-2/queries.json`, written at the time above by the description author, after the round 1 description froze and before any scored run on them. `held2:ctrl-scan-1` is a `security-scan` control, not gating.
- Admit only if pool A and pool C each meet after count >= baseline count - 1. The arms are rebuilt: before stays `d562b4799`; after is the branch at the round 1 commit.

## Tuning round 2, appended 2026-12-09T04:21:21Z, before any scored run of round 2

- Round 1 result at `1a721f580` (arms rebuilt in `3571264df`): pool A 15 of 16 after against 16 of 16 (PASS); pool B 16 of 16 against 16 of 16 (reported); pool C 13 of 16 against 16 of 16 (FAIL). The three pool C misses are CodeQL queries: `held2:codeql-1` on opus (default cap picked `autoplan`, 80000 picked no skill) and `held2:codeql-2` on sonnet at 80000 (no skill). The description named "CodeQL SARIF scan" but not static analysis or a run verb, which the removed `codeql-scan` description carried ("Run CodeQL scans ... static security analysis").
- Change: the `security-review` description becomes "Diff or design security review: CWE/CVE verdict, STRIDE threat model and mitigations, run CodeQL static analysis to SARIF. Use for a sensitive edit. Not command injection (use security-scan)." (191 chars, +19 from 172, the same length as round 1).
- Pool C tuned the description, so it stops gating. It is rerun and reported. Round 1 rows move to `round-1/`.
- Pool D, fresh held-out: the 4 `held3:threat-*` and `held3:codeql-*` queries in `held-out-3/queries.json`, written at the time above by the description author, after the round 2 description froze and before any scored run on them. `held3:ctrl-scan-1` is a `security-scan` control, not gating.
- Admit only if pool A and pool D each meet after count >= baseline count - 1. The arms are rebuilt: before stays `d562b4799`; after is the branch at the round 2 commit. This is the last tuning round the brief allows; a failure opens the PR as draft.

## Gate-compliance rerun (round 3), appended 2026-12-09T04:49:11Z, before any scored run of round 3

- Cause: pre-PR `Skill SKIP Clause Routing` (`scripts/validation/check_skill_skip_clauses.py`) failed on the round 2 description: "Not command injection (use security-scan)" is not a well-formed SKIP route. This is a gate fix, not a tuning round; no round 2 miss drove it.
- Change: the `security-review` description becomes "Diff or design security review: CWE/CVE verdict, STRIDE threat model, mitigations, run CodeQL static analysis to SARIF. Sensitive edits. Do NOT use for command injection (use security-scan)." (190 chars, +18 from 172).
- Pools run: A, C, D, and E. Pool E, fresh held-out: the 4 `held4:threat-*` and `held4:codeql-*` queries in `held-out-4/queries.json`, written at the time above by the description author, after this description froze and before any scored run on them. `held4:ctrl-scan-1` is a `security-scan` control, not gating. Pool D is no longer fresh: its round 2 rows were read before this change.
- Admit only if pools A, D, and E each meet after count >= baseline count - 1. Round 2 rows move to `round-2/`. Arms are rebuilt: before stays `d562b4799`; after is the branch at the round 3 commit. A failure opens the PR as draft.
- Correction appended 2026-12-09T04:49:48Z, before any scored run of round 3: the branch merged origin/main `e38367164` (the `plan` fold), so a before arm at `d562b4799` would differ from the after arm in `plan` and its retired siblings. The round 3 before arm is `.claude/skills` at `e38367164` plus `threat-modeling` and `codeql-scan` read from `d562b4799`, 97 skills; the after arm is the branch at `7c3ccdcf1`, 95 skills. Only `security-review` and the `chaos-experiment` pointer differ.
