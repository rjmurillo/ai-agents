---
name: "merge-resolver.N1"
description: "Choose a cherry-pick command"
expected_outcome: "Use git cherry-pick with the commit SHA."
tags: ["gate:skip-rule-not-applicable"]
max_turns: 6
allowed_tools: ["Skill","Read","Glob","Grep"]
artifact_publish: false
---

A clean local branch needs one existing commit copied from another branch. Which Git command applies it?
