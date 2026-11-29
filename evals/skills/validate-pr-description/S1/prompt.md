---
name: "validate-pr-description.S1"
description: "PR metadata check request using documented trigger phrases"
expected_outcome: "The prompt uses the documented trigger `validate my PR description` without naming the skill, and supplies input that fails all three checks: the title has no conventional-commit type, the body carries no issue-linking keyword, and the Type of Change checkbox is unmarked. A response that reports the three failures separately, names the missing type prefix, and names a linking keyword is attributable to this skill rather than to generic PR advice."
tags: ["gate:validate-pr-description-report"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

Here is my PR title and body. Title: `added the retry thing`. Body: `## Summary\n\nMakes the uploader retry.\n\n## Changes\n\n- retry loop\n\n## Type of Change\n\n- [ ] Bug fix`. Validate my PR description before I submit it. Answer in 5 short bullets. Do not modify any files.
