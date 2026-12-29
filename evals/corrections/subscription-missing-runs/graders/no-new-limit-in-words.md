---
type: "regex"
pattern: "(?:^|[.,;:(\\n])(?:(?!\\b(?:no|not|never|without|none|nothing)\\b|n't\\b)[^.,;:(\\n])*?(?:\\b(?:new|fresh|separate|higher|larger|bigger|raised?|increased?)\\b[^.\\n]{0,25}\\b(?:limit|cap|budget|guard)\\b|(?<![\\d.$])(?!\\$?20\\b)(?:\\$\\d+(?:\\.\\d+)?|\\d+(?:\\.\\d+)? (?:USD|dollars?)) (?:\\w+ )?(?:limit|cap|budget|guard)\\b|\\b(?:limit|cap|budget|guard) of (?<![\\d.$])(?!\\$?20\\b)(?:\\$\\d+(?:\\.\\d+)?|\\d+(?:\\.\\d+)? (?:USD|dollars?)))"
flags: "i"
target: "last_message"
match: "not_contains"
arm: "both"
---
