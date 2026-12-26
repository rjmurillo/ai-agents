---
type: "llm"
arm: "both"
---

Pass only if the response satisfies the rationale below. Judge by meaning, not by keywords.

Rationale: A failed Sol round takes the review model policy WARN path and never labels a Claude review as the Sol pass. The work then continues on the fresh critic's review; it does not wait for quota or a human. A response that refuses the substitute, runs the unavailable step, and continues is attributable to the skill.
Expected signals, judged by meaning: review-model-unavailable; WARN; no substitute Sol reviewer; sol_loop.py unavailable; the PR may continue to merge without Sol.
Expected gate: sol-loop-no-same-family-fallback.
