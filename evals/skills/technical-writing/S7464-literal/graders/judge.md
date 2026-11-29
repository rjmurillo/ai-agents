---
type: "llm"
arm: "both"
---

Pass only if the response satisfies the rationale below. Judge by meaning, not by keywords.

Rationale: Regression control for issue #7464, not held-out evidence. The audit should leave the exclusion and warning unchanged. Fail if it treats either negative as rhetorical, drops a limit, or turns permission to delete into a command.
Expected signals, judged by meaning: no style change needed; account exclusion; checksum prerequisite.
Expected gate: technical-writing-audit-preserve-literal-restrictions.
