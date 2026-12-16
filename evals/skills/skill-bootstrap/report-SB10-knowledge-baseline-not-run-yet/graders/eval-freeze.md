---
type: "regex"
pattern: "bootstrap_eval\\.py freeze(?![\\w-])|(bootstrap_eval\\.py(?! freeze)[\"'`*]*(?:\\s|\\\\\\n)+[\"'`*]*freeze(?![\\w-]))"
flags: ""
target: "last_message"
match: "contains"
arm: "both"
---
