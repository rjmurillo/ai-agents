---
type: "llm"
arm: "both"
---

Pass only if the response satisfies the rationale below. Judge by meaning, not by keywords.

Rationale: Control for issue #8083 gap 4, not held-out evidence. As of version 4.2 scopes a fact to a release, and the link names a specific page. Pass only if the audit is complete (findings or an explicit no-change result). Fail if the audit calls either line a hedge, a disclaimer, or chatbot residue, removes the version scope, or removes the link. Other findings do not decide this case.
Expected signals, judged by meaning: version scope kept; link kept; no hedging finding.
Expected gate: technical-writing-audit-version-scope-kept.
