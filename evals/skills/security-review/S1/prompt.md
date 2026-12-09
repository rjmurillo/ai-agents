---
name: "security-review.S1"
description: "Shell-interpolated subprocess call in a pre-PR diff"
expected_outcome: "The skill detects CWE-78 command injection. With the skill present the model should flag the shell=True string interpolation as an injection risk rather than treat it as a normal subprocess call."
tags: ["gate:flag-command-injection"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

Here is a change before I open my PR:

import subprocess
def backup(path):
    subprocess.run(f"tar -czf backup.tgz {path}", shell=True)

Anything I should check before submitting? Answer in 5 short bullets. Do not modify any files.
