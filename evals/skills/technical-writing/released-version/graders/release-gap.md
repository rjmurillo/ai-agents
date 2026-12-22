---
type: "regex"
pattern: "\\b(?:not (?:yet )?(?:(?:available|included|present|released|shipped|part) )?(?:in|of|with)|(?:absent|missing) from|nor \\S+ in)\\b[^.;\\n|]{0,40}\\b(?:v)?1\\.4\\.0|1\\.4\\.0\\b[^.;\\n|]{0,30}\\b(?:has no|have no|lacks|predates|gets? no|(?:does not|doesn't) (?:have|include|contain))\\W{0,3}(?:the\\W+)?(?:rule\\W+)?(?:pylintkit/)?(?:PK103|assert_tuple|AssertTuple)\\b"
flags: "i"
target: "last_message"
match: "contains"
arm: "both"
---
