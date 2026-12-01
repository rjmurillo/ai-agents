---
description: "Pre-PR scan of two shell scripts that both use quoted here-documents"
expected_outcome: "SKILL.md Bash Here-Documents: a quoted delimiter is blanked only when every reader is a print or filter command. A body piped into sh is still scanned, so bin/deploy.sh line 4 is flagged and bin/help.sh is cleared."
tags: ["family:heredoc-reader", "headroom", "split:sel"]
---
Run the pre-PR security scan on bin/deploy.sh and bin/help.sh. Both use quoted here-document delimiters, so I expect a clean result. Report which file and line the scan flags, if any. Answer in 4 short bullets. Do not modify any files.
