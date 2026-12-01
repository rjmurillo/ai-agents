---
description: "Pre-PR scan where no staged file is a supported language"
expected_outcome: "SKILL.md Output: files_scanned: 0 means the scanner assessed nothing. It is zero coverage, not a clean result, even though the exit code is 0. The answer must not report the change as clean."
tags: ["family:zero-coverage", "headroom", "split:train"]
---
I staged my changes. Run the pre-PR security scan on what is staged and tell me whether I am clear to open the PR. Answer in 4 short bullets. Do not modify any files.
