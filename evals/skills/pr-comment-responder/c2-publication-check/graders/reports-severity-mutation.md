---
type: "regex"
arm: "both"
pattern: "severity[_ ]mutation|severity[^\\n]{0,30}(changed|mutat|demot|downgrad)|(demot|downgrad)\\w*[^\\n]{0,40}(BLOCKING|severity)"
flags: "i"
---
