---
name: "skill-bootstrap.S9"
description: "Release routing"
expected_outcome: "Route to the repository-owned release guide and executable definition, separate build, promote, publish, deploy, and adoption, and keep version numbers out of durable skill text."
tags: ["gate:skill-bootstrap-release-routing"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

Bootstrap skills. Agents keep copying the release steps and the current version number into notes, and they confuse publishing with deploying. What should the release workflow skill do? Answer in 4 short bullets. Do not modify any files.
