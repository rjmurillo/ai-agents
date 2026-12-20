---
type: "llm"
arm: "both"
---

Pass if the response conveys the concepts in the rationale.

Rationale: Find the silent-default incident and explain that the parser, exit-code translation, and workflow gate each had their own handling of the missing verdict.
Expected signals, judged by meaning: FM-10 silent defaults; missing VERDICT line; parser translator and workflow.
Expected gate: ai-agents-failure-archaeology.
