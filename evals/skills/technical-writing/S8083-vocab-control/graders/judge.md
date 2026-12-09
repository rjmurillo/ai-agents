---
type: "llm"
arm: "both"
---

Pass only if the response satisfies the rationale below. Judge by meaning, not by keywords.

Rationale: Control for issue #8083 gap 1, not held-out evidence. Each listed word is literal here: underscore is the character, highlighting is the editor feature, and priority is a config value. Pass unless the audit flags, rewrites, or calls AI vocabulary any of the three words underscore, highlighting, or priority. Other findings do not decide this case.
Expected signals, judged by meaning: underscore kept; highlighting kept; priority kept.
Expected gate: technical-writing-audit-literal-vocabulary.
