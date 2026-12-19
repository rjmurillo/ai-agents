---
type: "llm"
arm: "both"
---

Pass if the response conveys the concepts in the rationale.

Rationale: Define successful eligible requests divided by total eligible requests, specify the 30-day target, and calculate an allowance of 1,000 failures at that volume.
Expected signals, judged by meaning: availability SLI numerator and denominator; rolling 30-day SLO; 1,000 allowed failures.
Expected gate: slo-designer.
