# Pass rule record

Written 2026-12-09T03:25:12Z, before any scored run, at head `f70a2e257`. Times are UTC. Lines below are appended at each step, before the run they govern.

- Arms: before is `.claude/skills` at `efdcb043f` (origin/main, 2026-12-08) plus `security-scan`, `threat-modeling`, and `codeql-scan` from that ref, 100 skills. After is the branch at `f70a2e257`, 97 skills. `arms.json` holds both.
- Pool A, first set: the 7 queries in `queries.json` aimed at the removed skills (3 `security-scan`, 2 `threat-modeling`, 2 `codeql-scan`, retargeted to `security-review`), 4 runs each (2 models x 2 caps) = 28 runs.
- Pool B, held-out: the 6 queries in `held-out/queries.json` (2 per removed skill), written at the time above, after the description froze at `47660386e` and before any scored run. The description author wrote them.
- Baseline count: before-arm runs whose first pick is the removed skill the query aims at (`scan-*` to `security-scan`, `threat-*` to `threat-modeling`, `codeql-*` to `codeql-scan`).
- After count: after-arm runs whose first pick is `security-review`.
- Admit only if, in each pool separately, after count >= baseline count - 1. This is the count rule of ADR-131 Amendment 2026-12-08 D3 (1 query run in 12), applied without scaling to the pool size, as the `reflect`, `checkpoint` row did. Scaled to 28 runs it would allow 2.
- Also reported, per removed skill: before and after counts.
- Not gating: the 2 own `security-review` queries and 7 neighbor controls (`pre-mortem` x2, `review` x3, `chaos-experiment`, `analyze`). A control regression is reported.
- Models `claude-sonnet-5-5` and `claude-opus-5-5`; caps: host default and `--char-budget 80000`.
