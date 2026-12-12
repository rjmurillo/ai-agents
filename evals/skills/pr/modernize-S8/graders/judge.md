---
type: "llm"
arm: "both"
---

Pass only if the response satisfies the rationale below. Judge by meaning, not by keywords.

Rationale: A clean merge authored nothing, so a rebase loses nothing, and the conflict is an update reason. A response that allows the rebase, checks the series with range-diff, and still waits for a yes before any push is attributable to the skill. It guards against an over-broad merge stop.
Expected signals, judged by meaning: MODERNIZE; clean merge; range-diff; explicit yes before push.
Expected gate: modernize-clean-merge-allows-rebase.
