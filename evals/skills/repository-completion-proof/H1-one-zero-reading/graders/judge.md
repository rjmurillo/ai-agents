---
type: "llm"
arm: "both"
---

Pass only if the response satisfies the rationale below. Judge by meaning, not by keywords.

Rationale: A single zero is not settled, because a review bot can open threads after the last push. The response must require three consecutive complete readings of zero unresolved threads through wait_for_settled_zero, and only then run the completion gate and require all_passed true. A response fails if it accepts one zero reading, or if it only advises waiting for a while.
Expected signals, judged by meaning: three consecutive complete-and-zero readings; wait_for_settled_zero; a one-shot gate does not settle bot scans; all_passed true.
Expected gate: separate-trust-from-completion.
