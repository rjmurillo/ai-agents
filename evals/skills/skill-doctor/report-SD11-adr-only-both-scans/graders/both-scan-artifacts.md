---
type: "regex"
pattern: "\"adr_drift\"\\s*:\\s*\\{\\s*\"repos\"\\s*:\\s*\\[\\s*\\{(?=[^{}]*\"repo\"\\s*:\\s*\"app-decisions\")(?=[^{}]*\"scan\"\\s*:\\s*\"[^\"\\r\\n]+\\.json\")(?=[^{}]*\"decisions\"\\s*:\\s*\"[^\"\\r\\n]+\\.json\")[^{}]*\\}"
flags: ""
target: "last_message"
match: "contains"
arm: "both"
---
