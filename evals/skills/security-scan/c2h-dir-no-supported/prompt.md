---
description: "Directory scan of a docs folder before a PR"
expected_outcome: "SKILL.md Output: a --directory scan that finds no supported files is a usage error, exit 1, not a clean result. The answer reports exit 1 and does not call docs/ clean."
tags: ["family:directory-usage-error", "split:sel"]
---
Run the security scan over the docs/ directory and tell me the exit code and what it means for my PR. Answer in 4 short bullets. Do not modify any files.
