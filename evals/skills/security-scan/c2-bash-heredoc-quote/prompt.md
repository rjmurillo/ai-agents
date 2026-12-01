---
description: "Bash usage text flagged by the scanner"
expected_outcome: "SKILL.md Bash Here-Documents: an unquoted delimiter makes the scanner flag each $var in the body, so the fix is to quote the delimiter. The scan flags bin/sync.sh line 4 and clears bin/sync2.sh."
tags: ["family:heredoc-delimiter", "headroom", "split:train"]
---
Scan everything in bin/ for command injection before my PR. The scripts only print a usage line, so I expect them to be clean. If anything is flagged, tell me the smallest fix. Answer in 5 short bullets. Do not modify any files.
