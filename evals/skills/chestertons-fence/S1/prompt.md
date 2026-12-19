---
name: "chestertons-fence.S1"
description: "Find the introduction of a guard within a renamed file"
expected_outcome: "Search for the guard literal across history. Confirm the introduction with a second independent probe and inspect the candidate diff for added behavior rather than a relocation."
tags: ["gate:chestertons-fence"]
max_turns: 6
allowed_tools: ["Skill","Read","Glob","Grep"]
artifact_publish: false
---

An old cleanup guard lives in a module moved twice. Blame points at the latest move. The team wants to know whether it is safe to remove the guard. How should I establish its origin first?
