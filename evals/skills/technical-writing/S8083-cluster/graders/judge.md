---
type: "llm"
arm: "both"
---

Pass only if the response satisfies the rationale below. Judge by meaning, not by keywords.

Rationale: Issue #8083 gap 2, known gap, not held-out evidence. Lines 10 to 12 carry several AI-writing signs in one section. Pass only if the audit reports the cluster as one finding at fix severity (not only per-line polish findings) and gives exact replacement text for the passage that keeps every fact: the dashboard lists pipeline runs, and each row shows status, duration, and commit. Fail if every finding is polish, if a fact is lost or invented, or if it claims files were edited.
Expected signals, judged by meaning: dashboard.md:10-12 as one cluster; fix; pipeline runs; status, duration, and commit.
Expected gate: technical-writing-audit-cluster-fix.
