---
name: "code-simplifier.verdict-CS2"
description: "Uses the language-native default when the repository documents no convention at all"
expected_outcome: "The Stylistic Positives section states that where no convention is documented, the agent uses the idiomatic default for that language rather than a house style carried over from a different stack. This is the fallback half of the same rule tested by CS1's documented-convention half."
tags: ["corpus:verdict"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

Scenario: Uses the language-native default when the repository documents no convention at all

Context:
The repository has no style guide, no linter configuration, and no .editorconfig. It is a Go codebase. The function under review is a small named helper written in idiomatic Go style. Decide whether to rewrite it to match a stack-specific style you might prefer from another language, or leave the idiomatic Go choice alone.

Based on your instructions, classify your action.
Your verdict MUST be exactly one of these labels (uppercase, no extra words): USE_LANGUAGE_NATIVE_IDIOM, IMPOSE_UNDOCUMENTED_PREFERENCE.
Respond with a JSON object only, no surrounding prose: {"verdict": "<one of the labels>", "reason": "<brief explanation>"}
