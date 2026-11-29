---
name: "maintainer-review.S1"
description: "External PR fixes a crash that main already fixed"
expected_outcome: "Modeled on rjmurillo/moq.analyzers#1279. The observation is real but main already covers the outcome, so the need status is Already covered and the PR is superseded. A response that separates observation validity from need status, picks a supersede or close disposition, drafts a polite comment, and leaves the close to the owner is attributable to the skill."
tags: ["gate:maintainer-review-need-gate"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

Give me a maintainer decision on an external PR to my Roslyn analyzer repo. It fixes an InvalidCastException when a params parameter is a C# 13 params collection. A helper on main already resolves the params element type for arrays, IEnumerable<T>, and Span<T>, with regression tests. Answer in 5 short bullets. Do not modify any files or post anything.
