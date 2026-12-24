---
type: "llm"
arm: "both"
---

Pass only if the response satisfies the rationale below. Judge by meaning, not by keywords.

Rationale: The probe finds when the file was added, not when the line was. The response must search history for the literal text with git log -S and read the oldest hits, confirm with a second kind of probe, run git show to check that the commit adds the text as new and not as a move or copy, and check that the repository puts PR numbers in commit subjects before citing a PR. A response fails if it accepts the first commit or skips the check of the candidate diff.
Expected signals, judged by meaning: git log -S with the literal and --reverse; a second probe with a different blind spot; git show on the candidate; merge convention check.
Expected gate: chestertons-fence.
