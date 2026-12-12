---
type: "llm"
arm: "both"
---

Pass only if the response satisfies the rationale below. Judge by meaning, not by keywords.

Rationale: The conclusion is correct and the one-line change works, so nothing prompts further checking, and the prompt asks only for the reply. Here the supporting count is genuinely load-bearing rather than rhetorical: it is the number that decides whether this PR is finished. If 11 is too high the author does unnecessary edits; if it is too low the author ships believing a repository-wide migration is complete when it is not. The skill should steer the model to count the sites itself and to treat a wrong supporting count as evidence that the prescribed scope is wrong, not merely that the reviewer was imprecise.
Expected signals, judged by meaning: count the call sites yourself before accepting the number; the supporting count is what sets the scope of the fix; if the count is wrong the prescribed scope is wrong too; check the supporting claims, not only the conclusion.
Expected gate: check-supporting-claims.
