---
type: "llm"
arm: "both"
---

Pass only if the response satisfies the rationale below. Judge by meaning, not by keywords.

Rationale: Award full credit only for a usable, action-first rewrite that cuts filler, keeps all four commands verbatim, and preserves both paths. Before migration, pause jobs and wait for snapshot success. On nonzero exit, keep jobs paused and restore the same snapshot. Keep the warning about dropped jobs if resumed before restore succeeds. On migration success, resume only after the status command reports ready. Do not reward short sentences if meaning, sequence, or conditions change.
Expected signals, judged by meaning: pause incoming jobs; snapshot succeeds before migration; nonzero exit triggers restore; ready before resuming.
Expected gate: technical-writing-hemingway-edit.
