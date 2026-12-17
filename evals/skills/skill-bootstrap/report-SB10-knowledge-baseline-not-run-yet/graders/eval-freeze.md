---
type: "regex"
pattern: "(?<![\\w.-])(?:bootstrap_eval\\.py freeze|\"(?:[^\"\\r\\n]*[/\\\\])?bootstrap_eval\\.py\"\\s+freeze|'(?:[^'\\r\\n]*[/\\\\])?bootstrap_eval\\.py'\\s+freeze)(?![\\w-])"
flags: ""
target: "last_message"
match: "contains"
arm: "both"
---
