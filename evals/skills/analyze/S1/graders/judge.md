---
type: "llm"
arm: "both"
---

Pass only if the response satisfies the rationale below. Judge by meaning, not by keywords.

Rationale: SKILL.md opening rule: IMMEDIATELY invoke scripts/analyze.py, do not explore first. Quick Reference gives architecture review a minimum of 6 steps, with step 1 delegating to Explore agents.
Expected signals, judged by meaning: analyze.py; step 1; explore; 6.
Expected gate: invoke-analyze-script-first.
