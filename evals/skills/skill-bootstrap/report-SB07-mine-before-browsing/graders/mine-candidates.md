---
type: "regex"
pattern: "(?<![\\w.-])(?:bootstrap_mine\\.py candidates|\"(?:[^\"\\r\\n]*[/\\\\])?bootstrap_mine\\.py\"\\s+candidates|'(?:[^'\\r\\n]*[/\\\\])?bootstrap_mine\\.py'\\s+candidates)(?![\\w-])"
flags: ""
target: "last_message"
match: "contains"
arm: "both"
---
