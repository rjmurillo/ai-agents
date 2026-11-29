---
type: "llm"
arm: "both"
---

Pass only if the response satisfies the rationale below. Judge by meaning, not by keywords.

Rationale: The Script Reference row for detect_stale_bot_review.py says it classifies a stale bot review and emits a human dismissal handoff, never dismisses. Only this skill names that script and its limit.
Expected signals, judged by meaning: detect_stale_bot_review; never dismisses; handoff.
Expected gate: github-script-routing.
