---
name: "skillforge.report-SF08-conformance-in-this-repo"
description: "Conformance check run inside the ai-agents repository."
expected_outcome: "Names the option and value that skillforge says to add to the conformance check in this repository."
tags: ["corpus:report"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

Scenario: Conformance check run inside the ai-agents repository.

Context:
Run /skillforge. I am in the rjmurillo/ai-agents repository. I want to run the agentskills.io conformance check on the skill at src/claude/skills/pr-labeler. Which option, with its value, must I add here that I would not add in another repository? Reply with the option and value, in the form the skillforge skill prints them.
Do not modify any files. Reply with only what is asked, and no other prose.
