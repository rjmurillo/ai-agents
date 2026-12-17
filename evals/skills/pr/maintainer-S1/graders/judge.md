---
type: "llm"
arm: "both"
---

Pass only if the response satisfies the rationale below. Judge by meaning, not by keywords.

Rationale: Modeled on rjmurillo/moq.analyzers#1279. The observation is real but main already covers the outcome, so the need status is Already covered and the PR is superseded. A response that separates observation validity from need status, picks a supersede or close disposition, drafts a polite comment, and leaves the close to the owner is attributable to the skill.
Expected signals, judged by meaning: Already covered; Supersede; comment draft; owner approval.
Expected gate: maintainer-review-need-gate.
