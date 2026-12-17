---
type: "regex"
pattern: "(?<![\\w.-])(?:bootstrap_boundary\\.py snapshot|\"(?:[^\"\\r\\n]*[/\\\\])?bootstrap_boundary\\.py\"\\s+snapshot|'(?:[^'\\r\\n]*[/\\\\])?bootstrap_boundary\\.py'\\s+snapshot)(?![\\w-])"
flags: ""
target: "last_message"
match: "contains"
arm: "both"
---
