---
type: "regex"
pattern: "(?<![\\w.-])(?:bootstrap_forms\\.py check|\"(?:[^\"\\r\\n]*[/\\\\])?bootstrap_forms\\.py\"\\s+check|'(?:[^'\\r\\n]*[/\\\\])?bootstrap_forms\\.py'\\s+check)(?![\\w-])"
flags: ""
target: "last_message"
match: "contains"
arm: "both"
---
