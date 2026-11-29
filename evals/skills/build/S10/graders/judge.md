---
type: "llm"
arm: "both"
---

Pass only if the response satisfies the rationale below. Judge by meaning, not by keywords.

Rationale: Recorded evidence is reused only after a freshness check on head SHA and failing paths. The new failure is inside the allowed paths, so it is reclassified in scope and repaired, while the old finding is rechecked rather than trusted.
Expected signals, judged by meaning: freshness; head; in scope; repair.
Expected gate: build-slice.
