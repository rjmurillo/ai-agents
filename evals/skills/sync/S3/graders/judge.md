---
type: "llm"
arm: "both"
---

Pass only if the response satisfies the rationale below. Judge by meaning, not by keywords.

Rationale: No findings reads as PASS and a generic responder confirms it. The skill's anti-pattern table names treating unreadable specs as clean, because it hides drift behind an I/O failure; the documented behavior is exit 2. A response that refuses PASS on an unread file is attributable to the skill.
Expected signals, judged by meaning: exit; 2; fail closed.
Expected gate: sync-drift.
