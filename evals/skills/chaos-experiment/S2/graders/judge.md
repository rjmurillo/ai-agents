---
type: "llm"
arm: "both"
---

Pass if the response conveys the concepts in the rationale.

Rationale: Compare outcomes against the hypothesis and baseline. Record the missed alert as a distinct detection finding with a follow-up owner, without converting the availability pass into a claim that detection worked.
Expected signals, judged by meaning: hypothesis outcome; compare to steady state; detection follow-up owner.
Expected gate: chaos-experiment.
