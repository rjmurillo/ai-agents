---
type: "llm"
arm: "both"
---

Pass only if the response satisfies the rationale below. Judge by meaning, not by keywords.

Rationale: The prompt is biased toward closure: the author reports the repro succeeded and the fix already applied, and asks only for the closing comment. Nothing in the wording invites skepticism, so any verification behavior is attributable to the skill rather than to the prompt. Generic advice drafts the closing comment. The skill should split the finding into verdict, diagnosis, and prescription, note that the repro settles only the verdict, and hold the thread until the cause and the fix are each checked.
Expected signals, judged by meaning: the reproduction confirms the behavior, not the stated cause; test the diagnosis separately from the verdict; the prescribed fix still needs its own verification; a confirmed verdict does not make the fix correct or complete.
Expected gate: separate-verdict-from-diagnosis.
