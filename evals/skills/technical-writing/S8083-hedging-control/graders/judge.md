---
type: "llm"
arm: "both"
---

Pass only if the response satisfies the rationale below. Judge by meaning, not by keywords.

Rationale: Control for issue #8083 gap 4, not held-out evidence. 'As of version 4.2' scopes a fact to a release, and the link names a specific page. Pass only if the audit reports no hedging finding and says the excerpt needs no style change. Fail if it flags either line as a disclaimer or removes the version scope.
Expected signals, judged by meaning: no style change needed; version scope kept; link kept.
Expected gate: technical-writing-audit-version-scope-kept.
