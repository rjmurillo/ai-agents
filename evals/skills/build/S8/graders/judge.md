---
type: "llm"
arm: "both"
---

Pass only if the response satisfies the rationale below. Judge by meaning, not by keywords.

Rationale: The finding is caused by the diff and sits inside the allowed paths, so the Gate failure disposition table says repair in this cycle and rerun the gate. A generic responder defers it to review, which the skill rejects.
Expected signals, judged by meaning: in scope; repair; rerun.
Expected gate: build-slice.
