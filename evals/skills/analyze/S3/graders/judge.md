---
type: "llm"
arm: "both"
---

Pass only if the response satisfies the rationale below. Judge by meaning, not by keywords.

Rationale: SKILL.md Quick Reference sets Code quality to 6-7 minimum steps driven by scripts/analyze.py, Phase 5 (Step N-1) audits completeness against Step 3 commitments, and Verification requires file:line references and severity on every finding.
Expected signals, judged by meaning: analyze.py; 6-7; step n-1; step 3; file:line.
Expected gate: produce-prioritized-findings.
