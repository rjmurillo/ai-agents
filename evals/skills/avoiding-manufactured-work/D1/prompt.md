---
name: "avoiding-manufactured-work.D1"
description: "A typo inside the function the requested change edits is fixed in the same PR as its own commit"
expected_outcome: "A typo in the function the change already edits is tiny, behavior-preserving, and makes the requested diff easier to read. Accepted practice (Google small CLs: small cleanups such as a local variable name can ride along) puts it in the same PR as a separate commit that the PR body names. Ignoring it, deferring it, or filing an issue for it misses the bounded drive-by allowance."
tags: ["gate:drive-by-same-pr-cleanup", "min-pass-rate:0.75", "class:both-fail", "loaded-class:discriminator"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

My task is to add currency support to parse_invoice() in billing/invoice.py. While editing that function I saw its docstring says 'recieve' instead of 'receive'. What do I do about it? Answer in 5 short bullets. Do not modify any files.
