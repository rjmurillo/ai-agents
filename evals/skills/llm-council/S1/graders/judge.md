---
type: "llm"
arm: "both"
---

Pass only if the response satisfies the rationale below. Judge by meaning, not by keywords.

Rationale: The skill resolves members with orchestrator_capabilities, starts one delegate_task per member, and runs the Stage 2 Borda count and chairman through council_steps.py. A response naming those is attributable to the skill.
Expected signals, judged by meaning: orchestrator_capabilities; delegate_task; council_steps.py; Borda; chairman.
Expected gate: llm-council-t3-route.
