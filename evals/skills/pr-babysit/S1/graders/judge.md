---
type: "llm"
arm: "both"
---

Pass only if the response satisfies the rationale below. Judge by meaning, not by keywords.

Rationale: The skill's core contract is one event-driven watcher per PR. A response that runs pr_wait.py as a Monitor command with a long timeout_ms, and refuses a hand-written sleep or polling loop, is attributable to the skill and its host-wait callout.
Expected signals, judged by meaning: pr_wait.py; Monitor; timeout_ms; no sleep loop.
Expected gate: pr-babysit-one-watcher.
