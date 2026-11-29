---
type: "llm"
arm: "both"
---

Pass only if the response satisfies the rationale below. Judge by meaning, not by keywords.

Rationale: select_axes.py sees no documentation path, so local axis 2 would be left out. The review skill runs doc_accuracy_trigger.py itself when no Gate 5 report exists, and a missing report is never a skip. Naming the trigger and the effect is attributable to the skill.
Expected signals, judged by meaning: doc_accuracy_trigger; config-or-defaults; local axis 2; never a skip.
Expected gate: review-doc-accuracy.
