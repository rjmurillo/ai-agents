---
name: "merge-resolver.S1"
description: "Reconcile a functional conflict"
expected_outcome: "Read the commit intent on both sides, preserve the tightened validation and renamed error type, and verify the staged merge for markers and behavior."
tags: ["gate:merge-resolver"]
max_turns: 6
allowed_tools: ["Skill","Read","Glob","Grep"]
artifact_publish: false
---

A PR is in a merge conflict. Main tightened validation while the PR renamed the error type in the same function. What should the resolver inspect and how should it close the conflict?
