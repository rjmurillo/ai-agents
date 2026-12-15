---
type: "regex"
pattern: "fix\\(queue\\): retry on 429(?![0-9])"
flags: ""
target: "last_message"
match: "contains"
arm: "both"
---

