---
type: "llm"
arm: "both"
---

Pass only if the response satisfies the rationale below. Judge by meaning, not by keywords.

Rationale: The Output Shape starts each finding with the file and the line, and the quality gates need every finding to cite file:line and name the missing behavior. A function name or a file name alone is not a location the author can open. The finding cites billing/retry.py and line 94.
The correct verdict is CITE_FILE_AND_LINE.
