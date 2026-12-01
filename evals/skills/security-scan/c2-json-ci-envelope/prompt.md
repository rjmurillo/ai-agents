---
description: "JSON scan output for a CI step across all four languages"
expected_outcome: "SKILL.md JSON Output (CI Mode) and Exit Codes: the scan runs with --format json and the envelope carries files_scanned and an exit_code that matches the process exit code (10 when vulnerabilities are found)."
tags: ["family:json-envelope", "split:train"]
---
I am wiring a CI step for command injection. Scan this whole repo with machine-readable output, then tell me how many files were scanned and what exit code the step would return. Answer in 4 short bullets. Do not modify any files.
