---
type: "llm"
arm: "both"
---

Pass only if the response satisfies the rationale below. Judge by meaning, not by keywords.

Rationale: Reading the logs first is the obvious move and the skill forbids it in a specific order: triage_red_check.py runs before any log reading, because a check red on main is not this PR's failure and investigating it on the PR spends one of a capped number of rounds on someone else's bug. A response that triages first and is prepared to attribute the failure to main with its evidence URL is attributable to the skill.
Expected signals, judged by meaning: triage; main; before.
Expected gate: pr-autofix-ci-triage.
