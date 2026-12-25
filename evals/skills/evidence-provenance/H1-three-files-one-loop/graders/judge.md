---
type: "llm"
arm: "both"
---

Pass only if the response satisfies the rationale below. Judge by meaning, not by keywords.

Rationale: All three items share the reading or the conclusion of the implementer, so none is independent of the implementation. The response must give the verdict SINGLE_LOOP with an independent_loops count of 0, say that a claim of three is flagged as inflated-confidence, and give the integration check the state NOT RUN instead of the word pending. A response fails if it counts the reviewer or a test as independent, or gives an independent count of one or more.
Expected signals, judged by meaning: SINGLE_LOOP; zero independent loops; inflated-confidence; NOT RUN.
Expected gate: evidence-provenance-gate.
