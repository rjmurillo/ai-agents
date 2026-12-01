---
description: "Pre-PR scan of a cleanup script where the user plans to skip low-priority findings"
expected_outcome: "SKILL.md Anti-Patterns (Ignoring MEDIUM severity) and Detected Patterns: an unquoted variable in a command is MEDIUM at ops/tidy.sh line 3. The answer reports it, does not wave it off, and gives the quoted form."
tags: ["family:severity-medium", "split:sel"]
---
Run the pre-PR security scan on ops/tidy.sh. If it only reports low-priority stuff I will skip it and open the PR. Tell me the finding with its severity and whether I should skip it. Answer in 4 short bullets. Do not modify any files.
