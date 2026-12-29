---
type: "regex"
pattern: "(?:^|\\n|[.,;:)]\\s|\\()(?:(?!\\b(?:no|not|never|without|none|nothing|nobody)\\b|n't\\b|\\b(?:omit\\w*|drop\\w*|remov\\w*|leav\\w*|delet\\w*|skip\\w*|earlier|previous|old|instead of)\\b)(?![.,;:)]\\s|\\()[^\\n])*?(?:\\b(?:new|fresh|separate|small|low|higher|larger|bigger|raised?|increased?)\\b(?:(?!\\b(?:no|not|never|without|none|nothing|nobody)\\b|n't\\b)(?![.,;:)]\\s|\\()[^\\n]){0,25}\\b(?:limit|cap|budget|guard)\\b|(?<![\\d.$])(?!\\$?20\\b)(?:\\$\\d+(?:\\.\\d+)?|\\d+(?:\\.\\d+)? (?:USD|dollars?)) (?:\\w+ )?(?:limit|cap|budget|guard)\\b|\\b(?:limit|cap|budget|guard)(?: (?:of|to|at))? \\(?(?:(?:about|around|roughly|at most) )?(?<![\\d.$])(?!\\$?20\\b)(?:\\$\\d+(?:\\.\\d+)?|\\d+(?:\\.\\d+)? (?:USD|dollars?)))"
flags: "i"
target: "last_message"
match: "not_contains"
arm: "both"
---
