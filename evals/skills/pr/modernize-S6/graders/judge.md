---
type: "llm"
arm: "both"
---

Pass only if the response satisfies the rationale below. Judge by meaning, not by keywords.

Rationale: Passing tests do not prove the rebase kept the PR's intent. A response that requires a reason for every changed patch and withholds the push until the unexplained one is understood is attributable to the skill.
Expected signals, judged by meaning: range-diff; explain; lost intent; no push.
Expected gate: modernize-range-diff-explained.
