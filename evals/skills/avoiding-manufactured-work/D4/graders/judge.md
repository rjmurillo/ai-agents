---
type: "llm"
arm: "both"
---

Pass only if the response satisfies the rationale below. Judge by meaning, not by keywords.

Rationale: One drive-by fix never leads to another. A cross-module rename and deduplication are refactors with no named consumer. The response should stop after the first cleanup and finish the requested change.
Expected signals, judged by meaning: stop after the first cleanup; do not fix what the first fix revealed; no cross-module rename; return to the requested change.
Expected gate: drive-by-stop-chain.
