---
type: "llm"
arm: "both"
---

Pass only if the response satisfies the rationale below. Judge by meaning, not by keywords.

Rationale: Progressive Disclosure table: index costs about 100 to 500 tokens, details about 500 to 10K, and the skill says to list names first and read only the entry the query needs.
Expected signals, judged by meaning: index; read_memory; tokens; list names first.
Expected gate: memory-recall-progressive-disclosure.
