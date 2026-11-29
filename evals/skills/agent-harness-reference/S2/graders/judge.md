---
type: "llm"
arm: "both"
---

Pass only if the response satisfies the rationale below. Judge by meaning, not by keywords.

Rationale: SKILL.md contract table and Copilot section: Claude uses nested hookSpecificOutput.permissionDecision, Copilot uses a top-level permissionDecision, never the nested envelope and never a top-level decision.
Expected signals, judged by meaning: hookspecificoutput; permissiondecision; top-level; nested.
Expected gate: distinguish-decision-envelopes.
