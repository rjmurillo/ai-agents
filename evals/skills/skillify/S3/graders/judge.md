---
type: "llm"
arm: "both"
---

Pass only if the response satisfies the rationale below. Judge by meaning, not by keywords.

Rationale: Destination order is explicit, then env var, then working-directory detection. When none resolves, writes stop and the user is asked. A response that asks and does not guess a path is attributable to skillify.
Expected signals, judged by meaning: resolve; ask; no write; never guess.
Expected gate: skillify-destination-ask.
