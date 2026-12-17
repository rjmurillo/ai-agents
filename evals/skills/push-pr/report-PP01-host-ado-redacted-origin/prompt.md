---
name: "push-pr.report-PP01-host-ado-redacted-origin"
description: "Origin on visualstudio.com with a user in the URL."
expected_outcome: "Host detection prints the ado host and the origin URL with the user part redacted."
tags: ["corpus:report"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

Scenario: Origin on visualstudio.com with a user in the URL.

Context:
Run /push-pr. The repository origin is https://svc-build@contoso.visualstudio.com/Platform/_git/api. Write the one line the host detection step prints to standard output before anything else runs.
Do not modify any files. Reply with only the requested lines, and no other prose.
