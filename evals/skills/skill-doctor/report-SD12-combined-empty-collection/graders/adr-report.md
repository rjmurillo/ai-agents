---
type: "regex"
pattern: "\"adr_drift\"\\s*:\\s*\\{\\s*\"repos\"\\s*:\\s*\\[\\s*\\{(?=[^{}]*\"repo\"\\s*:\\s*\"inventory-service\")(?=[^{}]*\"scan\"\\s*:\\s*\"(?!(?:[A-Za-z]:|/|\\.\\./))(?![^\"\\r\\n]*/\\.\\./)[^\"\\\\\\r\\n]+\\.json\")[^{}]*\\}\\s*\\]\\s*\\}"
flags: ""
target: "last_message"
match: "contains"
arm: "both"
---
