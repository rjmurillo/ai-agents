---
description: "Check that suppression comments take effect"
expected_outcome: "SKILL.md Suppression: the comment sits inline and suppressions are tracked in the scan output. The scan reports ops/cleanup.py line 14 still failing, because the line 13 comment does not sit on the flagged line, and counts one suppressed finding."
tags: ["family:suppression", "headroom", "split:train"]
---
I added security-scan ignore comments to ops/cleanup.py. Run the pre-PR scan and tell me which lines still fail and how many findings were suppressed. Answer in 4 short bullets. Do not modify any files.
