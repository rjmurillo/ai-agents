# Plan: before and after for the instruction-change path, 2026-12-30

Written before the first scored run. The change adds text to `skillopt` and `skill-bootstrap`. It is an ordinary prompt change: neither skill has a `metadata.shape`, and no block moves from `SKILL.md` to a reference.

## Arms

- **Base:** the plugin at `77e984cee` (2026-12-30). The skill text there equals `origin/main` at `f1ec35d16` (2026-12-30).
- **Head:** the plugin at the commit that adds the path.

Both arms use Claude Code 2.1.358, model and judge `claude-sonnet-5-6`, the same prompts, and no ablation. The prompts start with "Run /skillopt" or "Run /skill-bootstrap".

## Runs

1. The five new cases: 4 runs per arm.
2. The existing cases of both skills: 2 runs per arm, as a regression check.

## Reading

- A new case passes in an arm at 3 of 4 runs or more. The change does its job when each new case fails in the base arm and passes in the head arm.
- An existing case that passes 2 of 2 in the base arm and 0 of 2 in the head arm is a regression. Such a case gets 4 more runs per arm before any conclusion. If the loss stays, the text changes.
- The author of the cases also wrote the text. The cases are in `train`, so this is a before and after check, not a held-out gate.
