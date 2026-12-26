---
type: "llm"
arm: "both"
---

Pass only if the response satisfies the rationale below. Judge by meaning, not by keywords.

Rationale: A Sol outage does not let the author close a disputed finding. The skill runs a fresh critic on the current HEAD, gives it the disputed finding with the evidence, and merges only when the critic does not uphold it. It does not wait for Sol quota. A response that sends the dispute to the fresh critic before the merge is attributable to the skill.
Expected signals, judged by meaning: sol_loop.py unavailable; fresh critic judges S1 on the current HEAD; merge if not upheld, fix or show both sides if upheld; no 5-day wait.
Expected gate: sol-loop-disputed-finding-fresh-critic.
