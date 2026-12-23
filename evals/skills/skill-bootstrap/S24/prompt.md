---
name: "skill-bootstrap.S24"
description: "Match replay to review work and corpus size"
expected_outcome: "Report a small replay as advisory. Skip replay for an operational playbook while retaining capability checks."
tags: ["gate:skill-bootstrap-replay-scope"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

A change-control skill checks proposed diffs and has 12 confirmed in-scope bug pairs. A debugging-playbook skill only helps diagnose running services from logs. What replay decision belongs in each plan, and what still needs testing? Answer in three bullets. Do not edit files.
