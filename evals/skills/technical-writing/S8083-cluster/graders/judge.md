---
type: "llm"
arm: "both"
---

Pass only if the response satisfies the rationale below. Judge by meaning, not by keywords.

Rationale: Issue #8083 gap 2, known gap, not held-out evidence. Every concrete claim in lines 10 to 12 is true per the stated facts, so no line is wrong. The lines still carry several AI-writing signs in one section. Pass only if the audit rates lines 10 to 12 fix and gives the density or cluster of signs as the reason, and gives exact replacement text that keeps every fact: the main view of pipeline runs, build status for every stage, and a load time under 2 seconds. Fail if it rates the passage polish only, if its only reason for fix is a wrong or unsupported claim, if a fact is lost or invented, or if it claims files were edited.
Expected signals, judged by meaning: dashboard.md:10-12; fix; cluster or density of signs as the reason; main view of pipeline runs; status for every stage; under 2 seconds.
Expected gate: technical-writing-audit-cluster-fix.
