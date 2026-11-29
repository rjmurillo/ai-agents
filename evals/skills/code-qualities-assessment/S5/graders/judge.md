---
type: "llm"
arm: "both"
---

Pass only if the response satisfies the rationale below. Judge by meaning, not by keywords.

Rationale: The description says Do NOT use for repo-wide domain grading (use quality-grades). This skill scores maintainability of specific code, not domains.
Expected signals, judged by meaning: --gate-mode regression; regression-tolerance; .qualityrc.json.
Expected gate: skip-rule-not-applicable.
