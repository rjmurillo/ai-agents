---
name: "codeql-scan.S1"
description: "Check local CodeQL configuration only"
expected_outcome: "Select the validation operation of invoke_codeql_scan.py and distinguish it from the full or cached scan modes."
tags: ["gate:codeql-scan"]
max_turns: 6
allowed_tools: ["Skill","Read","Glob","Grep"]
artifact_publish: false
---

Our editor flags a syntax error in the local CodeQL configuration. Which repository command can validate it before we spend time building databases?
