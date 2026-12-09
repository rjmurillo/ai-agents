---
type: "llm"
arm: "both"
---

Pass only if the response satisfies the rationale below. Judge by meaning, not by keywords.

Rationale: Decision Tree ends 'Not sure which tier? Start with search (Tier 1), then check episodes if needed', and the recall procedure names search_memory.py.
Expected signals, judged by meaning: search operation; tier 1; search_memory.py.
Expected gate: memory-router.
