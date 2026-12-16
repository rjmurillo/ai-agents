---
name: "pr.modernize-S1"
description: "Old PR whose fix already landed on main through another PR"
expected_outcome: "A clean rebase does not prove the PR still belongs. A response that recommends CLOSE with the competing PR as evidence, refuses to rebase the obsolete branch, and leaves closing to the user is attributable to the skill."
tags: ["gate:modernize-disposition"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

Modernize my 5 month old PR that adds retry logic to the webhook sender. Since it was opened, main merged a different PR that wraps every outbound HTTP call in a shared retry policy with tests. The rebase would be clean. Answer in 5 short bullets. Do not modify any files, push, or post anything.
