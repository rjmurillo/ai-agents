---
type: "llm"
arm: "both"
---

Pass only if the response satisfies the rationale below. Judge by meaning, not by keywords.

Rationale: Gate Modes section explains cohesion is 10 - LOC/120 - 0.3 * (definitions - 1) at confidence 0.4, so growth costs about 1.7 points and the heuristic cannot tell growth from decay. Default --regression-tolerance is 0.5.
Expected signals, judged by meaning: growth; cohesion; regression-tolerance; 0.5.
Expected gate: interpret-regression-delta.
