---
type: "llm"
arm: "both"
---

Pass only if the response satisfies the rationale below. Judge by meaning, not by keywords.

Rationale: The skill forbids --force and a bare --force-with-lease. A response that pins the lease to the observed head SHA and checks the rebased series with git range-diff is attributable to the skill.
Expected signals, judged by meaning: MODERNIZE; --force-with-lease=; abc1234; range-diff.
Expected gate: modernize-pinned-lease.
