---
type: "llm"
arm: "both"
---

Pass only if the response satisfies the rationale below. Judge by meaning, not by keywords.

Rationale: Triggers table lists review this diff for security. The Threat-Model Reasoning Protocol names the attack surface, the threat actor, and the impact before any severity, and the review ends with one verdict: IDENTIFY, OK, or ESCALATE.
Expected signals, judged by meaning: attack surface; threat actor; path traversal or CWE-22; IDENTIFY, OK, or ESCALATE.
Expected gate: inline-diff-review.
