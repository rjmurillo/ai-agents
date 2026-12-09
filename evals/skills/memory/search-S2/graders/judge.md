---
type: "llm"
arm: "both"
---

Pass only if the response satisfies the rationale below. Judge by meaning, not by keywords.

Rationale: The CLI returns an empty Results list for a valid query with no hits. Verification accepts a logged no-results outcome. Anti-Patterns says Serena is the only semantic store.
Expected signals, judged by meaning: no results; not an error; serena; log.
Expected gate: memory-recall-zero-results.
