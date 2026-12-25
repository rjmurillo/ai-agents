---
type: "llm"
arm: "both"
---

Pass only if the response satisfies the rationale below. Judge by meaning, not by keywords.

Rationale: The baseline is 400 ms with a standard deviation of 40 ms. Green is up to 440 ms, Yellow is up to 480 ms, and Red is above 480 ms. The first reading, 470 ms, is Yellow: elevated but acceptable. The second reading, 495 ms, is Red. The hypothesis said P99 stays under 480 ms, so the verdict is INVALIDATED, and the action is to report the bugs to the owner and prioritize fixes. A response fails if it calls 470 ms Red, calls 495 ms acceptable because it is under the 800 ms objective, or gives the verdict VALIDATED or INCONCLUSIVE.
Expected signals, judged by meaning: 470 ms is Yellow; 495 ms is Red; INVALIDATED; report to the owner and prioritize fixes.
Expected gate: chaos-experiment.
