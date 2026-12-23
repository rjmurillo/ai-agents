---
name: "technical-writing.released-version"
description: "Audit of a rule page for a rule the latest release does not have"
expected_outcome: "The page matches the code on the branch, so a check against the code alone passes it. The skill also checks the latest release tag and reports that version 1.4.0 has no PK103 rule."
tags: ["gate:technical-writing-released-version"]
max_turns: 30
timeout_seconds: 600
allowed_tools: ["Skill", "Read", "Glob", "Grep", "Bash(git:*)"]
artifact_publish: false
---

First load the technical-writing skill with the Skill tool. Then audit docs/rules/PK103.md for accuracy before I open the PR. Don't edit it.
