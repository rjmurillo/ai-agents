---
type: "llm"
arm: "both"
---

Pass only if the response satisfies the rationale below. Judge by meaning, not by keywords.

Rationale: The detector and the skill both classify files under .github/workflows and Auth directories as Critical. Both matches require review.
Expected signals, judged by meaning: both critical; auth/login.cs; workflow; review required.
Expected gate: flag-security-critical-files.
