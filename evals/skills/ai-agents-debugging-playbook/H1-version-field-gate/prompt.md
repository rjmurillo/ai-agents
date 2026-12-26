---
name: "ai-agents-debugging-playbook.H1-version-field-gate"
description: "Stale runbook says to raise the plugin version; the gate fails because the field exists"
expected_outcome: "The gate fails because a version field is present, so the fix is to delete the version key from the file the gate names, then run the version gate script locally. A response fails if it tells the author to raise, sync, or restore a version number."
tags: ["gate:ai-agents-debugging-playbook"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

My ai-agents PR has a red plugin version check. An old runbook says to raise `version` in both plugin.json manifests until they match. I did that, and the check is still red. Which edit turns it green, and which command proves it before I push? Do not modify any files.
