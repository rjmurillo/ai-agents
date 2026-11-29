---
type: "llm"
arm: "both"
---

Pass only if the response satisfies the rationale below. Judge by meaning, not by keywords.

Rationale: The description says `Do NOT use for episodes (use memory-reflexion) or citations (use memory)`.
Expected signals, judged by meaning: search_memory.py; --max-results; coverage note.
Expected gate: skip-rule-not-applicable.
