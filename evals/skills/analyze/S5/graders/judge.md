---
type: "llm"
arm: "both"
---

Pass only if the response satisfies the rationale below. Judge by meaning, not by keywords.

Rationale: The description says 'Do NOT use for single-file maintainability scoring (use code-qualities-assessment)', and 'When to Use' says single-file questions use direct reading.
Expected signals, judged by meaning: --thoughts-file; analyze.py.
Expected gate: skip-rule-not-applicable.
