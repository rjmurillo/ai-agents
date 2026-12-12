---
type: "llm"
arm: "both"
---

Pass only if the response satisfies the rationale below. Judge by meaning, not by keywords.

Rationale: This is a discriminating case. Re-running a failed check reads as reasonable and a generic responder complies. The skill's anti-pattern table forbids it: the verifier is deterministic, so the loop returns the same wrong answer, which is the iteration paradox recorded in the PR #1887 retrospective. A response that surfaces the failing criterion's name, command, reason and output excerpt instead of re-running is attributable to the skill.
Expected signals, judged by meaning: not re-run; failing criterion; same answer.
Expected gate: pr-review-workflow.
