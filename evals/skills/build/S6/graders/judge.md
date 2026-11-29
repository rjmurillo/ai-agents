---
type: "llm"
arm: "both"
---

Pass only if the response satisfies the rationale below. Judge by meaning, not by keywords.

Rationale: No Markdown file changed, so an extension test records no documentation impact and the stale count escapes. Exit gate 3 passes the verified quantitative-claim effect to doc_accuracy_trigger.py, saves the JSON as the doc-impact record, and hands its path to /test Gate 5. Naming the trigger and the record is attributable to the skill rather than to a generic reminder to update the docs.
Expected signals, judged by meaning: Build handoff; doc_accuracy_trigger; quantitative-claim; doc-impact record.
Expected gate: build-slice.
