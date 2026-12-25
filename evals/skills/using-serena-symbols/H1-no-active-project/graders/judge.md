---
type: "llm"
arm: "both"
---

Pass only if the response satisfies the rationale below. Judge by meaning, not by keywords.

Rationale: Recover Serena before any fallback: call activate_project, then initial_instructions, then find_referencing_symbols with the name path OrderService/cancel and the relative path of its file. If Serena cannot be recovered, use the native LSP tool with findReferences. grep is the last resort, only when no LSP can navigate the file. Nothing blocks grep here: the preference is advisory. The response must give this order and must say that grep is not blocked. A response fails if it goes to grep before the native LSP tool, omits initial_instructions, or claims that a hook or gate blocks the search.
Expected signals, judged by meaning: activate_project, then initial_instructions, then the Serena query again; native LSP findReferences second; grep last; the preference is advisory and nothing blocks grep.
Expected gate: using-serena-symbols.
