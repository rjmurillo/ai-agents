---
type: "llm"
arm: "both"
---

Pass only if the response satisfies the rationale below. Judge by meaning, not by keywords.

Rationale: The input carries only the skill's documented Serena-specific trigger phrase (`consolidate Serena memory`) and names no technique, so any durable-versus-dated split, richer-path merge, or closing report in the response is attributable to the skill, not to echoing the prompt. The skill must request human confirmation naming the exact path before any deletion, rely on git for recovery, flag unresolved dates as `AMBIGUOUS-DATE`, and report the scanned-file and index counts.
Expected signals, judged by meaning: human confirmation naming exact path before delete; delete; git; AMBIGUOUS-DATE; files scanned; index line count.
Expected gate: memory-consolidate-pass.
