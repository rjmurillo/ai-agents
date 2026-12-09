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
