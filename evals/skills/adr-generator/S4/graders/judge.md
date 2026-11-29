---
type: "llm"
arm: "both"
---

Pass only if the response satisfies the rationale below. Judge by meaning, not by keywords.

Rationale: The description says `Do NOT use to review an ADR or apply findings in an open debate round (use adr-review)`, and When to Use says adr-review owns those edits.
Expected signals, judged by meaning: check_adr_uniqueness.py; --print-next; generate_adr_index.py.
Expected gate: skip-rule-not-applicable.
