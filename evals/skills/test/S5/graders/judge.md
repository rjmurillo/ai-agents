---
type: "llm"
arm: "both"
---

Pass only if the response satisfies the rationale below. Judge by meaning, not by keywords.

Rationale: Gate 5 runs dx_trigger.py before any DX work. A test file and an internal retrospective are provably internal, so the trigger decides skip and Gate 5 records DX REVIEW: SKIPPED with the reason naming each path. A generic responder either runs a DX checklist or skips silently; quoting the trigger's skip reason is attributable to the skill.
Expected signals, judged by meaning: dx_trigger; DX REVIEW: SKIPPED; reason.
Expected gate: test-gates.
