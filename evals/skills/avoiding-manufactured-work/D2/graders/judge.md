---
type: "llm"
arm: "both"
---

Pass only if the response satisfies the rationale below. Judge by meaning, not by keywords.

Rationale: A confirmed defect that changes behavior needs its own review and must be revertable alone. With authority to open PRs for defects found along the way, it gets its own branch and PR with a reproducing test. Bundling it into the currency PR, or dropping it unreported, both miss the rule.
Expected signals, judged by meaning: separate branch and PR; do not bundle it; failing test as proof; named impact.
Expected gate: drive-by-separate-pr-defect.
