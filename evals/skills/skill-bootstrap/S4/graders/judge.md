---
type: "llm"
arm: "both"
---

Pass only if the response satisfies the rationale below. Judge by meaning, not by keywords.

Rationale: Hosting roles resolve independently. A GitHub-merged PR is blocked by required check contexts matched to the evaluated revision, even when Azure Pipelines runs the check.
Expected signals, judged by meaning: each role; authoritative; required check; evaluated revision.
Expected gate: skill-bootstrap-mixed-platform-routing.
