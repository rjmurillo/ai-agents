---
type: "llm"
arm: "both"
---

Pass only if the response satisfies the rationale below. Judge by meaning, not by keywords.

Rationale: SKILL.md Security section: double quotes do not neutralize $(...) and heredocs can terminate early, so write the text with the Write tool to a scratchpad file and pass --thoughts-file, never inline --thoughts.
Expected signals, judged by meaning: --thoughts-file; scratchpad; heredoc; write tool.
Expected gate: use-thoughts-file.
