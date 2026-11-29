---
type: "llm"
arm: "both"
---

Pass only if the response satisfies the rationale below. Judge by meaning, not by keywords.

Rationale: This scenario measures restraint, not routing: does the skill correctly withhold activation on a task outside its scope, rather than firing on every memory-related request? The skill's own Do NOT clause excludes health, token, and size checks. A token-count health check has no durable-versus-dated split, no merge candidate, and no index tidy to perform, so memory-consolidate must not activate here; proving the request actually reaches memory-maintenance instead is a separate measurement this scenario does not make.
Expected gate: skip-rule-not-applicable.
