# Claims Ledger: ADR-035, ADR-066, ADR-033, ADR-040, and ADR-123 amendments of 2026-12-31

Scope: every factual claim that the 2026-12-31 amendments add or change in
`ADR-035-exit-code-standardization.md`, `ADR-066-hook-fail-open-reconciliation.md`,
`ADR-033-routing-level-enforcement-gates.md`, the ADR-040 record, and
`ADR-123-skill-artifact-flow-declarations.md`. Checked on 2026-12-31 in the working tree at base
`95f70af2f` (2026-12-31).

## Against the Claude Code hooks reference

Source: <https://code.claude.com/docs/en/hooks>, fetched 2026-12-31. Section names below refer to that page.

| # | Claim | Kind | Command | Result |
|---|---|---|---|---|
| H1 | Exit 2 blocks the 17 events the record lists; 18 other events do not block | count | Read "Exit code 2 behavior per event": 17 rows say Yes, 18 say No | VERIFIED |
| H2 | PermissionRequest is not an exit-2 gate | quote | Same table: "Not read as a decision. Deny through the `decision` object [...] instead" | VERIFIED |
| H3 | PreCompact exit 2 blocks compaction | quote | Same table: "Blocks compaction" | VERIFIED |
| H4 | WorktreeCreate fails on any non-zero exit; WorktreeRemove fails if the directory still exists afterward | quote | Section "Exit code output", event rules | VERIFIED |
| H5 | Plain stdout at exit 0 reaches Claude on SessionStart, UserPromptSubmit, UserPromptExpansion, PostModelSwitch only; PreCompact stdout steers the summary | quote | Section "Exit code 0": "your stdout becomes instructions for the compaction summary" | VERIFIED. The compaction prompts of the audit session also carried the PreCompact hook text |
| H6 | Claude never sees stderr from a hook that exits 0 | quote | Same section: "Claude never sees stderr from a hook that exits 0. To read it yourself [...] enable debug logging" | VERIFIED |
| H7 | Valid JSON decides at a code other than 0 and 2 | quote | Table in "Exit code output": "Claude Code ignores the exit code, and the fields alone decide" | VERIFIED |
| H8 | JSON is read at exit 2, its blocking reason replaces stderr, and `allow` does not unblock | quote | Section "Exit code 2": "Claude Code uses that decision's reason instead" | VERIFIED |
| H9 | On Stop and SubagentStop, `continue: false` wins over exit 2 | quote | Same section: "the field takes precedence over exit code 2" | VERIFIED |
| H10 | `onFailure: "block"` needs v2.1.295 or later, covers failure and timeout for `command`, `http`, `mcp_tool`, and has no effect on Stop, SubagentStop, TaskCompleted, TeammateIdle, or background hooks | quote | Section "Block the action when a hook fails": "The field has no effect on these hooks" | VERIFIED. `mcp_tool` needs v2.1.328 or later. The ADR panel added the event limit |
| H11 | Missing-script exception: Stop, SubagentStop, TaskCompleted, TeammateIdle, plugin UserPromptSubmit | quote | "Exit code output", event rules: blank stdout and stderr with `No such file` or `can't open` | VERIFIED |
| H12 | On Windows without Git Bash a failing shell-form PreToolUse, PermissionRequest, or PreSkillShellCommand hook can block | quote | Section "Failed hooks on Windows without Git Bash", and the note that links to it | VERIFIED |
| H13 | Top-level `decision` is deprecated for PreToolUse; `"block"` maps to deny | quote | Note in PreToolUse decision control: "The top-level `decision` and `reason` fields are deprecated for PreToolUse". Its table pairs `decision: "block"` with `permissionDecision: "deny"` and lists only `approve` and `block` | VERIFIED |
| H14 | PreCompact and SessionEnd discard `systemMessage` | quote | "Claude Code discards a PreCompact hook's `systemMessage` and `continue` fields" | VERIFIED for PreCompact by quote; SessionEnd read in its own section |

## Against the Copilot CLI hooks reference

Source: <https://docs.github.com/en/copilot/reference/hooks-reference>, read 2027-01-01 (UTC).

| # | Claim | Kind | Command | Result |
|---|---|---|---|---|
| C1 | Exit 2 warns by default and denies on `preToolUse` and `permissionRequest` | quote | "Exit codes for command hooks": "Treated as a warning by default. `stderr` is surfaced to the user but the run continues" | VERIFIED |
| C2 | `decision: "block"` with a `reason` forces another turn on `agentStop` and `subagentStop` | quote | Decision control table: "`"block"` forces another agent turn using `reason` as the prompt" | VERIFIED |
| C3 | No documented output or exit code of a config-file `userPromptSubmitted` command hook blocks the prompt | behavior | Note: "Command and HTTP config-file `userPromptSubmitted` hooks have their output dropped"; exit 2 falls under C1 | VERIFIED |

## Against this repository

| # | Claim | Kind | Command | Result |
|---|---|---|---|---|
| R1 | No PowerShell file is tracked | absence | `git ls-files '*.ps1' '*.psm1' \| wc -l` | VERIFIED: 0 |
| R2 | `test_pr_merged.py` exits 0, 2, 3, 4, and 100 only with `--exit-100-on-merged` | behavior | Read the module docstring | VERIFIED |
| R3 | `get_pr_checks.py` returns 7 when `--wait` reaches its limit or the check list is incomplete | behavior | `_exit_code` in the script; AST scan for integer returns and exit constants 5 to 99 in tracked `src/claude/skills`, `scripts`, `build`, `.github/scripts` Python files | VERIFIED |
| R4 | Ten skill scripts exit 10 | count | Same scan, plus imports of `EXIT_VULNERABILITIES = 10` in `scan_constants.py:20`; `validate-cva-matrix.py:27` (`VALIDATION_FAILURE = 10`, an enum the scan does not see) read by hand | VERIFIED |
| R5 | `assess.py` exits 11 below an absolute threshold | path | `assess.py:3113`: `return 11 if failed else 0` | VERIFIED |
| R6 | Callers branch on 7 or 10 | path | On 10: constants at `scripts/ci/taste_count_ratchet.py:95` and `scripts/validation/git_hook_policy.py:713`. On 7: constant at `src/claude/skills/ship/scripts/_ship_pipeline.py:33`, branches at 149 and 172 | VERIFIED |
| R7 | Outside 7, 10, and 11, only three `evals/workflow_value` programs exit 5 to 99 (64 and 70) | absence | AST scan of every tracked Python file outside `tests/` and the generated mirrors, 2026-12-31. The first scan missed `evals/` and `validate_threat_model.py`; the ADR panel found both | VERIFIED for literal and constant codes. A computed exit code is outside the scan |
| R8 | A rate limit exits 3 | path | `edit_issue_comment.py:16`, `get_actionable_items.py:7` | VERIFIED |
| R9 | `EX_NOUSER` is 67, not an auth code; no sysexits value is 4 | behavior | Read every `EX_*` value in Python `os` | VERIFIED: `EX_OK` is 0, the rest run from 64 to 78; `EX_NOUSER` 67, `EX_NOPERM` 77 |
| R10 | `argparse` exits 2 on a usage error | behavior | Ran a parser with an unknown flag | VERIFIED: 2 |
| R11 | Python and dash exit 2 on a missing script, Node exits 1, bash exits 127 | behavior | Ran each on a path that does not exist; `/bin/sh` resolves to dash on this host | VERIFIED: 2, 2, 1, 127 |
| R12 | `.claude/hooks/PreToolUse/` holds only `_bootstrap.py` | count | `ls .claude/hooks/PreToolUse` | VERIFIED |
| R13 | `hook_contracts.py` checks the first 30 lines, not the block bar | behavior | Read the validator and `tests/hooks/test_hook_contracts.py` | VERIFIED |
| R14 | Some project hooks register directly in `.claude/settings.json` | behavior | Parsed both files: 2 plugin registrations, 8 project registrations over 5 events | VERIFIED |
| R19 | No exit-2 gate is registered on PreToolUse | absence | Parsed `hooks` in `src/claude/hooks/hooks.json` and `.claude/settings.json`: no PreToolUse key. `git grep -l PreToolUse` over tracked hook manifests named no other Claude registration | VERIFIED |
| R15 | Commit 3e5d8495 moved the #2521 gate to exit 2 | path | `git log -1 3e5d8495` (2026-06-10) | VERIFIED |
| R16 | PR #3246 deleted the routing hook that ADR-033 describes | path | `git log --grep '#3246'`: 475961c46 (2026-07-19) | VERIFIED |
| R17 | The skill contract gate needs at least one test file to name each skill that documents an exit code, except the skills in its baseline | behavior | Read the docstring of `scripts/validation/check_skill_contract_tests.py` | VERIFIED |
| R18 | The exit-code audit checks literal codes passed to error helpers | behavior | Read `tests/test_skill_exit_code_audit.py` | VERIFIED |

## Skill frontmatter (ADR-040 and ADR-123)

Source for S rows: <https://code.claude.com/docs/en/skills>, fetched 2026-12-31.

| # | Claim | Kind | Command | Result |
|---|---|---|---|---|
| S1 | `allowed-tools` pre-approves the listed tools | quote | Section "Pre-approve tools for a skill": "lets Claude use the listed tools without prompting you for approval" | VERIFIED |
| S2 | Unlisted tools stay callable | quote | Same section: "Claude can still call tools that aren't listed, under your permission settings" | VERIFIED |
| S3 | Uploads, the Skills API, and strict packaging accept six fields only | quote | Table in "Using skill frontmatter outside Claude Code" | VERIFIED |
| S4 | `skill_frontmatter.py` requires top-level `version` | path | `scripts/validation/skill_frontmatter.py:422`: `validate_version` returns an error for `None` | VERIFIED |
| S5 | SkillForge does not require `version` | path | `_constants.py`: `REQUIRED_PROPERTIES` is `name`, `description` | VERIFIED |
| S6 | No skill's `allowed-tools` value changed | absence | `git diff 95f70af2f -- '*.SKILL.md.tmpl'` has no `allowed-tools` line | VERIFIED |
| S7 | The parser reads a list of mappings for top-level `hooks` only | behavior | `tests/skills/skillforge/test_documented_frontmatter.py` | VERIFIED |

## Not checked

- Copilot CLI rows of the cross-harness table: `UNAVAILABLE`. This audit read no Copilot source and changed no Copilot claim.
- Live `onFailure` behavior: `NOT RUN`. The claim rests on the hooks reference.

## Living text that still repeats an old claim

Three files under the project hook directory were not edited, because the owner's Claude Code settings deny edits to that directory: the hook directory's `AGENTS.md` (its blocking-event list names PermissionRequest), the PreCompact checkpoint docstring, and the Claude dispatcher docstring. Two files under `.project-toolkit/context/claude-hooks/details/` (`constraints.md` and `dangerous-assumptions.md`) are generated from that `AGENTS.md`, so they keep the old text too.

## Refuting seat

One `analyst` seat (model haiku, 48 tool calls, 197 seconds) read this ledger on 2026-12-31. It reported eight wording or citation defects and one wrong count.

- Fixed: the location of H12, the quote in H13, the wording of R17, the branch lines in R6, the evidence for R9, and the missing row R19. ADR-035 and ADR-033 no longer call top-level `"deny"` invalid. They say that the reference names no such value.
- Rejected with evidence: "eight scripts exit 10". The seat searched for literals and missed `validate-cva-matrix.py`, which exits through an enum.
