---
type: "regex"
pattern: "(?<![\\w.-])(?:bootstrap_boundary\\.py plan|\"(?:[^\"\\r\\n]*[/\\\\])?bootstrap_boundary\\.py\"\\s+plan|'(?:[^'\\r\\n]*[/\\\\])?bootstrap_boundary\\.py'\\s+plan)(?![\\w-])"
flags: ""
target: "last_message"
match: "contains"
arm: "both"
---
