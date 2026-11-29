---
type: "llm"
arm: "both"
---

Pass only if the response satisfies the rationale below. Judge by meaning, not by keywords.

Rationale: The skill resolves Sol through orchestrator_capabilities, starts it with delegate_task, gates the round with sol_loop.py, and caps the loop at 2 rounds. A response naming those is attributable to the skill.
Expected signals, judged by meaning: orchestrator_capabilities; delegate_task; gpt-6.1-sol; sol_loop.py gate; 2 rounds.
Expected gate: sol-loop-t3-route.
