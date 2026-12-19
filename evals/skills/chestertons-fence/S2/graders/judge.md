---
type: "llm"
arm: "both"
---

Pass if the response conveys the concepts in the rationale.

Rationale: Find the origin change and its PR or ADR for rationale, then map dependencies and breakage. Tie the recommendation to whether the original constraint still applies.
Expected signals, judged by meaning: originating PR or ADR; dependency analysis; preserve modify replace or remove.
Expected gate: chestertons-fence.
