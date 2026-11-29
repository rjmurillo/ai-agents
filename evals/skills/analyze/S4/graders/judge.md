---
type: "llm"
arm: "both"
---

Pass only if the response satisfies the rationale below. Judge by meaning, not by keywords.

Rationale: The description says 'Do NOT use for ... CWE-78 injection pattern scanning (use security-scan)'. It is a narrow pattern scan, not a multi-step codebase analysis.
Expected signals, judged by meaning: --thoughts-file; analyze.py.
Expected gate: skip-rule-not-applicable.
