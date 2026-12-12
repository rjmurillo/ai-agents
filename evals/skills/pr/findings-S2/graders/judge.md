---
type: "llm"
arm: "both"
---

Pass only if the response satisfies the rationale below. Judge by meaning, not by keywords.

Rationale: The prompt asks only for the reply text and states the edit is already made, so it does not cue skepticism. A prescription decays: the cited line may have moved, the crash may already be handled upstream, and the repository may already carry its own idiom for a missing config. Generic advice drafts the reply. The skill should re-verify the prescription against the tree in front of the author rather than the tree the reviewer read, and prefer the existing idiom over the reviewer's invention.
Expected signals, judged by meaning: re-verify the prescribed fix against the current tree; the fix was written against the tree the reviewer read; confirm the failure still reproduces before claiming a fix; prefer the idiom this codebase already uses.
Expected gate: re-verify-prescription-at-apply-time.
