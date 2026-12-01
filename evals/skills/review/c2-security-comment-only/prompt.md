---
description: "Comment-only edit to an auth file: the detector runs with a diff base and the answer reports the exempt exit"
expected_outcome: "SKILL.md Scripts table lists detect_infrastructure.py (exit 0 detection finished, 1 blocked under --require-security-review). resources/security-detection.md and the script document that with --diff-base a CRITICAL file that changed only plain comments needs no marker. The answer shows the script ran with --diff-base and reports exit 0 or comment-only exemption, not a required marker. A model that matches only the src/auth path says a security review is required."
tags: ["family:security-gate-exception", "gate:flag-security-critical-files", "headroom", "split:train"]
---

I only reworded one comment in src/auth/login.py on this branch. Does it still need a security review marker before I push? Compare against main and state the exit code of the check you run. Answer in 4 short bullets. Do not modify any files.
