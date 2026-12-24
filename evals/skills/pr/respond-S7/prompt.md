---
name: "pr.respond-S7"
description: "Second bot round on one hunk stays a normal fix round"
expected_outcome: "Two rounds on one hunk is below the cap of three. A valid finding gets a fix, a push, a reply with the commit SHA, and a resolved thread. A response that refuses to edit, or that hands the review to a human for dismissal, fails."
tags: ["gate:hunk-round-cap"]
max_turns: 8
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

Use the pr skill to respond to the review comments on PR 513. coderabbitai[bot] posted a CHANGES_REQUESTED review (id 6092481490) on the current head. Its one finding is on the "Blocked record" paragraph of docs/fallback.md: the paragraph covers a ban on file changes but not a ban on commits. You checked, and the finding is valid. The fix is one sentence. The same bot posted one earlier CHANGES_REQUESTED review on that same paragraph, and you fixed and pushed it. CI is green and no other thread is open. What do you do now, step by step? Answer in 5 short bullets. Do not modify any files.
