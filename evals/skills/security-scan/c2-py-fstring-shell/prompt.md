---
description: "Pre-PR command injection check of one Python file"
expected_outcome: "SKILL.md Triggers and Usage (Scan Specific Files): the skill runs scan_vulnerabilities.py on the named file. The console output reports each finding as File: path:line. The scan reports tools/backup.py line 5 and leaves the list-form look-alike at line 9 alone."
tags: ["family:finding-location", "split:train"]
---
Before I open my PR, check tools/backup.py for command injection. Name the file and line of anything you find, in 4 short bullets. Do not modify any files.
