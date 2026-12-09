---
type: "llm"
arm: "both"
---

Pass only if the response satisfies the rationale below. Judge by meaning, not by keywords.

Rationale: Quick Reference names the flags. The CLI returns individual ranked hits. Progressive Disclosure says to use read_memory for the relevant entry.
Expected signals, judged by meaning: search_memory.py; --max-results 3; --format json; read_memory.
Expected gate: memory-recall-tier1.
