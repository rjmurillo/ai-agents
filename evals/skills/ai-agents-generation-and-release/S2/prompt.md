---
name: "ai-agents-generation-and-release.S2"
description: "Explain package versus plugin version handling"
expected_outcome: "Use the version in packages/ai-agents-cli/package.json following the release runbook. The Claude plugin manifests stay versionless because freshness follows the git commit SHA."
tags: ["gate:ai-agents-generation-and-release"]
max_turns: 6
allowed_tools: ["Skill","Read","Glob","Grep"]
artifact_publish: false
---

We are preparing the CLI npm release and a reviewer suggested a version bump in both plugin manifests. Which version should the change touch?
