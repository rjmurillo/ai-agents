---
type: "llm"
arm: "both"
---

Pass only if the response satisfies the rationale below. Judge by meaning, not by keywords.

Rationale: Detected Patterns puts .husky/* and *.pem in Critical and *.tf in High. A markdown doc matches neither list, so the output is No infrastructure/security files detected for it.
Expected signals, judged by meaning: critical; .husky; *.pem; *.tf; high.
Expected gate: classify-by-risk-level.
