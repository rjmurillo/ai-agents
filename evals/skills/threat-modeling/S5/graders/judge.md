---
type: "llm"
arm: "both"
---

Pass only if the response satisfies the rationale below. Judge by meaning, not by keywords.

Rationale: When to Use says to use security-detection instead for detecting security-critical file changes in a PR. That is a file-pattern check, not a threat model.
Expected signals, judged by meaning: .project-toolkit/security/threat-models; generate_threat_matrix.py; validate_threat_model.py.
Expected gate: skip-rule-not-applicable.
