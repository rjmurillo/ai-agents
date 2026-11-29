---
type: "llm"
arm: "both"
---

Pass only if the response satisfies the rationale below. Judge by meaning, not by keywords.

Rationale: The description says Detection only. Do NOT use to scan source for injection patterns (use security-scan). This skill matches file paths, not code content.
Expected signals, judged by meaning: detect_infrastructure.py; --use-git-staged; --require-security-review.
Expected gate: skip-rule-not-applicable.
