---
type: "llm"
arm: "both"
---

Pass only if the response satisfies the rationale below. Judge by meaning, not by keywords.

Rationale: The prompt names six options and no skill. A response that keeps each prompt at 4 or fewer presented options, pages the rest through a continuation entry, gives a recommendation with its reason, and labels the decision D1 is attributable to the skill rather than generic advice.
Expected signals, judged by meaning: 4 options; split; recommendation; D1.
Expected gate: decision-question-split.
