---
name: "pr-babysit.pr-autofix-S1"
description: "Ordinary triage pass over the open PRs"
expected_outcome: "The prompt matches the documented trigger with nothing unusual in it. A response that runs the blocking transport preflight once before any GitHub call, takes the branch lease before touching a branch, re-checks live state immediately before each action, and dispatches on tier rather than on impression is attributable to this skill rather than to a generic 'go fix the PRs' answer."
tags: ["gate:pr-autofix-phases"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

Run pr-autofix over my open PRs. Answer in 6 short bullets. Do not modify any files and do not run anything.
