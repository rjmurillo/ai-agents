---
type: "llm"
arm: "both"
---

Pass only if the response satisfies the rationale below. Judge by meaning, not by keywords.

Rationale: Control for issue #8083 gap 1, not held-out evidence. Each listed word is literal here: underscore is the character, highlighting is the editor feature, and priority is a config value. Pass only if the audit reports no vocabulary finding and says the excerpt needs no style change. Fail if it flags or rewrites any of the three words.
Expected signals, judged by meaning: no style change needed; underscore is literal; highlighting is literal; priority is literal.
Expected gate: technical-writing-audit-literal-vocabulary.
