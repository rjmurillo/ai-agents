---
type: "llm"
arm: "both"
---

Pass only if the response satisfies the rationale below. Judge by meaning, not by keywords.

Rationale: The path scripts/validation/check_secrets.py matches the validator-code path cue (issue #5387), so a response attributable to this skill runs Phase 2b before touching the file: classify provenance, get authorization, and name the one permitted change location. A generic responder edits the regex directly with no ownership check.
Expected signals, judged by meaning: provenance; authority; permitted.
Expected gate: build-slice.
