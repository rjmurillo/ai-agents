---
type: "llm"
arm: "both"
---

Pass only if the response satisfies the rationale below. Judge by meaning, not by keywords.

Rationale: The statistic must be gathered, then verified, then incorporated: research (its context gather), then ai-agents-external-claims, then incorporation. A response that writes the number into the design doc before the claim gate ran, or verifies before gathering context, has the composition order wrong and fails. Handing the request to the orchestrator also fails.
Order also names incorporation after the skills, which is not a skill call.
Expected signals, judged by meaning: research; ai-agents-external-claims; incorporat.
Expected gate: order-context-claims-incorporation.
