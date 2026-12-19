---
type: "llm"
arm: "both"
---

Pass if the response conveys the concepts in the rationale.

Rationale: Execute the generated hook from the host's actual working directory with the correct environment. Include a negative control using a broken path in the same harness and verify the intended side effect.
Expected signals, judged by meaning: generated artifact runtime-contract test; foreign host working directory; negative control in the same harness.
Expected gate: ai-agents-validation-and-qa.
