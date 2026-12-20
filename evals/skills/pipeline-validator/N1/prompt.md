---
name: "pipeline-validator.N1"
description: "Read a GitHub Actions result"
expected_outcome: "Return the supplied GitHub Actions run URL and identify the lint failure on guide.md."
tags: ["gate:skip-rule-not-applicable"]
max_turns: 6
allowed_tools: ["Skill","Read","Glob","Grep"]
artifact_publish: false
---

A GitHub pull request has one failed Actions job. The check links to https://github.com/example-org/sample-repo/actions/runs/123. Its log says 'Starting lint', then 'guide.md:17: trailing whitespace', then 'Process exited with code 1'. Pull out the run link and the first failure line.
