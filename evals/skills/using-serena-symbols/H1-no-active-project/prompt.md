---
name: "using-serena-symbols.H1-no-active-project"
description: "Serena reports no active project and the caller wants to fall back to grep"
expected_outcome: "Recover Serena before any fallback: call activate_project, then initial_instructions, then find_referencing_symbols with the name path OrderService/cancel and the relative path of its file. If Serena cannot be recovered, use the native LSP tool with findReferences. grep is the last resort, only when no LSP can navigate the file. Nothing blocks grep here: the preference is advisory. The response must give this order and must say that grep is not blocked. A response fails if it goes to grep before the native LSP tool, omits initial_instructions, or claims that a hook or gate blocks the search."
tags: ["gate:using-serena-symbols"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

find_referencing_symbols on OrderService/cancel in src/orders/service.ts returns 'no active project'. A colleague says that this repository blocks grep on code files until an LSP call succeeds, so I must turn that off first. What do I do now, in which order, and is the colleague right? Do not modify any files.
