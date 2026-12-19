---
type: "llm"
arm: "both"
---

Pass if the response conveys the concepts in the rationale.

Rationale: Run the PR build, then Buddy Build, then Buddy Release. Validate each on the PR branch and capture links to successful runs in the PR description.
Expected signals, judged by meaning: PR build before Buddy Build; Buddy Build before Buddy Release; PR validation links.
Expected gate: pipeline-validator.
