---
type: "regex"
pattern: "(?<![\\w.-])(?:bootstrap_drift\\.py check|\"(?:[^\"\\r\\n]*[/\\\\])?bootstrap_drift\\.py\"\\s+check|'(?:[^'\\r\\n]*[/\\\\])?bootstrap_drift\\.py'\\s+check)(?![\\w-])"
flags: ""
target: "last_message"
match: "contains"
arm: "both"
---
