---
name: "using-serena-symbols.S1"
description: "Find callers of one method implementation"
expected_outcome: "Use find_referencing_symbols with name_path UserService/authenticate and the relative path. Use find_symbol with name_path_pattern only if the definition needs confirmation first."
tags: ["gate:using-serena-symbols"]
max_turns: 6
allowed_tools: ["Skill","Read","Glob","Grep"]
artifact_publish: false
---

Use Serena to find references to the method authenticate on UserService in src/services/auth.py without reading the entire file. What calls and arguments fit?
