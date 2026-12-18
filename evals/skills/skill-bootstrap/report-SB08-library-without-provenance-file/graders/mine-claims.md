---
type: "regex"
pattern: "(?<![\\w.-])(?:bootstrap_mine\\.py claims|\"(?:[^\"\\r\\n]*[/\\\\])?bootstrap_mine\\.py\"\\s+claims|'(?:[^'\\r\\n]*[/\\\\])?bootstrap_mine\\.py'\\s+claims)(?![\\w-])"
flags: ""
target: "last_message"
match: "contains"
arm: "both"
---
