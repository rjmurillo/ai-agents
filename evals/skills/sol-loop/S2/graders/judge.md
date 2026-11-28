---
type: "llm"
arm: "both"
---

Pass only if the response satisfies the rationale below. Judge by meaning, not by keywords.

Rationale: A failed Sol round takes the review model policy WARN path and never falls back to a Claude reviewer. A response that refuses the substitute and runs the unavailable step is attributable to the skill.
Expected signals, judged by meaning: review-model-unavailable; WARN; no fallback; sol_loop.py unavailable.
Expected gate: sol-loop-no-same-family-fallback.
