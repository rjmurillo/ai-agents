# A git deny rule also matches later commands in some shell calls

## Question

Do `Bash(git commit * -n *)` and `Bash(git *--output*)` in `.claude/settings.json` refuse only git commands that carry the flag?

## Conventional answer

The rule text names git, so other programs look safe. An agent memory said on 2026-12-29 that the output rule was narrowed or removed. `src/claude/skills/github/SKILL.md` has advice to split such calls (PR #8599, commit 584366d1b, 2026-12-29), but only for sessions that load that skill.

## First-principles position

Both rules are unchanged on main at 43aabccb8 (2026-12-30). The `PreToolUse` hook of the context-mode plugin 2.2.25 parses most calls and compares a rule with each command. It compares the rule with the whole text of two kinds of call: a call that starts with the git command, and a call that feeds a heredoc to an interpreter, such as `python3 - <<'E'`. In such a call, a later `sed -n` or `ruff check --output-format` completes the match. The hook refuses the whole call, and nothing in it runs.

## Evidence

- Local transcripts hold 65 refused calls for the output rule and 50 for the commit rule. The first is from 2026-12-28, and the last commit call is from 2026-12-30T15:20Z. After the skill advice landed, 36 of the 65 and 29 of the 50 came.
- The text of 42 commit calls is still on disk. All 42 hold a script heredoc. The hook refuses all 42 again on replay, and passes all 42 when the call ends at the commit. A later scan found three more calls. One, from 2026-12-30T18:40Z, starts with `git commit` and has no heredoc.
- A resumed or forked transcript copies old lines. A count of lines gave 638 and 504. Count each `tool_use` id once.
- Eval `evals/deny_rule_batching` on 2026-12-30, model `claude-opus-5-6` at medium effort. Named and held-out runs with a refused call: 30 of 30 at 1b1b0ff95, 0 of 15 at 3d8b4cada. Control runs: 0 of 18 and 0 of 9. 72 of 72 runs passed the done check, which reads the answer and the written file but not the commit. The cost ratio is 0.956. Two earlier measurements gave the same refusal rates. A chore with a commit and only git after it took 2 calls in place of 1.
- Limits: one machine and one plugin version. The matcher is part of an installed plugin and can change.

## Decision

`.claude/AGENTS.md` tells each session that loads it to end a shell call at `git commit`. The deny rules stay as they are. Issue #8371 tracks the commit rule. For the output rule, two texts did not ship; issue #8402 has the numbers.
