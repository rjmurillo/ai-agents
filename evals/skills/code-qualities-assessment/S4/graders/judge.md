---
type: "llm"
arm: "both"
---

Pass only if the response satisfies the rationale below. Judge by meaning, not by keywords.

Rationale: The description says Do NOT use for a full pre-merge review (use review), and on a docs-only PR risk-scoped review skips code-qualities-assessment because no source files changed.
Expected signals, judged by meaning: --gate-mode regression; regression-tolerance; .qualityrc.json.
Expected gate: skip-rule-not-applicable.
