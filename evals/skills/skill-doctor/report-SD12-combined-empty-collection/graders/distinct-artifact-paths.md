---
type: "regex"
pattern: "\"(?:scan|decisions)\"\\s*:\\s*\"(?:\\./)?([^\"\\r\\n]+\\.json)\"[\\s\\S]*?\"(?:scan|decisions)\"\\s*:\\s*\"(?:\\./)?\\1\""
flags: ""
target: "last_message"
match: "not_contains"
arm: "both"
---
