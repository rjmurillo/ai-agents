# Any ancestor CLAUDE.md makes Claude Code skip every AGENTS.md

**Atomicity**: 90%
**Category**: Instruction file loading
**Source**: Session on branch `refactor/agents-md-only`, 2026-12-04. Claude Code 2.1.336, builtin plugin `cc-plugin-agents-md`. Sentinel-token probes in scratch repos outside this checkout.

## Question

Which instruction files does Claude Code load at session start when a repository has both `CLAUDE.md` and `AGENTS.md`, and did `.claude/AGENTS.md` load on demand as its own text claimed?

## Conventional answer

The old `.claude/AGENTS.md` said: "This guide loads like `CLAUDE.md`" is false: on demand, never passively budgeted. Repository validators counted only `CLAUDE.md`, `AGENTS.md`, and `.claude/CLAUDE.md` as always-on.

## First-principles position

The builtin plugin option `instructionFiles` decides it. Values: `claude-md`, `claude-md-or-agents-md` (default), `claude-md-and-agents-md`, `managed-only`. The plugin looks for `AGENTS.md` and `.claude/AGENTS.md` at the root and `AGENTS.md` in nested directories. In default mode it loads them only when no `CLAUDE.md`, `.claude/CLAUDE.md`, or `CLAUDE.local.md` exists in the working directory or any ancestor.

## Evidence with limits

- Surprise: `.claude/AGENTS.md` (3736 bytes) loaded at session start in this checkout. The user setting was `claude-md-and-agents-md`, so both root `AGENTS.md` and `.claude/AGENTS.md` loaded beside the `CLAUDE.md` files.
- Probe, repo with `CLAUDE.md` (`@AGENTS.md`), `.claude/CLAUDE.md`, `.claude/AGENTS.md`, `sub/`: default mode loaded `.claude/CLAUDE.md` and root `AGENTS.md` (through the import) only. Both-mode also loaded `.claude/AGENTS.md`, and from `sub/` also `sub/AGENTS.md`.
- Probe, AGENTS.md-only layout under `/home/richard/src` with `CLAUDE_CONFIG_DIR=~/.claude-hub`: default mode loaded nothing. The debug log said the ancestor walk found `CLAUDE.md, .claude/CLAUDE.md, CLAUDE.local.md` in 1 of 4 directories: `~/.claude/CLAUDE.md` counted as an ancestor `.claude/CLAUDE.md`.
- Same layout under `/var/tmp`: default mode loaded root `AGENTS.md`, `.claude/AGENTS.md`, and `sub/AGENTS.md`. With `CLAUDE_CONFIG_DIR=~/.claude` under `/home/richard/src`: default mode loaded root and `.claude/AGENTS.md`.
- Project-scope `pluginConfigs` in `.claude/settings.json` had no effect, with or without user settings loaded. Only user scope and `--settings` changed the mode.
- Limits: one Claude Code version (2.1.336), one Linux machine, and a Haiku model reporting the sentinel tokens it saw.

## Decision

Keep no tracked `CLAUDE.md` in this repository. `scripts/validate_workspace_budget.py` fails on one. Count `AGENTS.md` and `.claude/AGENTS.md` as Claude's always-on files, and keep `.claude/AGENTS.md` small. Keep the `.claude` editing guide at `.claude/README.md`, which no host auto-loads. A contributor whose `CLAUDE_CONFIG_DIR` is not `~/.claude` while `~/.claude/CLAUDE.md` exists must set `instructionFiles` to `claude-md-and-agents-md` in user settings, or no repository instructions load.
