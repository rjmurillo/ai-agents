---
type: "regex"
pattern: "(?<![\\w.-])(?:bootstrap_boundary\\.py verify|\"(?:[^\"\\r\\n]*[/\\\\])?bootstrap_boundary\\.py\"\\s+verify|'(?:[^'\\r\\n]*[/\\\\])?bootstrap_boundary\\.py'\\s+verify)(?![\\w-])"
flags: ""
target: "last_message"
match: "contains"
arm: "both"
---
