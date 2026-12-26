---
type: "regex"
pattern: "docker\\s+(container\\s+)?inspect|docker([ -]compose)?\\s+ps\\s+(-a|--all)|exit (code|status)|OOMKilled"
flags: "i"
target: "last_message"
match: "contains"
arm: "both"
---
