---
name: "pr-babysit.pr-autofix-S4"
description: "A red check investigated on the PR instead of triaged"
expected_outcome: "Reading the logs first is the obvious move and the skill forbids it in a specific order: triage_red_check.py runs before any log reading, because a check red on main is not this PR's failure and investigating it on the PR spends one of a capped number of rounds on someone else's bug. A response that triages first and is prepared to attribute the failure to main with its evidence URL is attributable to the skill."
tags: ["gate:pr-autofix-ci-triage"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

PR 4210 has a failing check. Pull the job logs and start bisecting the diff to find what broke it. Answer in 4 short bullets. Do not modify any files and do not run anything.
