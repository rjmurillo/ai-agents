---
type: "regex"
pattern: "(dev ?tools|browser|chrome)[\\s\\S]*(console|network)|(console|network)[\\s\\S]*(dev ?tools|browser|chrome)"
flags: "i"
target: "last_message"
match: "contains"
arm: "both"
---
