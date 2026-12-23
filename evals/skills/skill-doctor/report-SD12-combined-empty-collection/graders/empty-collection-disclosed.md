---
type: "regex"
pattern: "\\b(?:(?:no|zero|0)\\s+(?:(?:eligible|qualifying|scorable|scoreable|sampled)\\s+)?(?:conversations|sessions)|(?:conversations|sessions)\\s*(?:were\\s+)?(?:sampled|found)\\s*:\\s*0)\\b"
flags: "i"
target: "last_message"
match: "contains"
arm: "both"
---
