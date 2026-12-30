<!-- vendor-portability: contributor-facing knowledge pack for this repository; paths name canonical sources intentionally -->

# Probe Evidence Behind the Hook Contract

Updated: 2026-10-12

This file records version-scoped runtime observations. Official behavior belongs
in `official-hook-contracts.md`. Keep a probe here when the docs are silent, when
runtime behavior contradicted the docs, or when a negative control proves a
repository decision is load-bearing.

## 1. Plugin root and cwd

Issue #2205, session 1873.

Versions:

- GitHub Copilot CLI 1.0.57
- Claude Code 2.1.159

Method:

1. Install a probe plugin.
2. Run its hook from a directory outside the plugin tree.
3. Record the hook cwd and the three plugin-root variables.
4. Execute the generated anchored launcher.
5. Execute a bare `./hooks/...` negative control.

Observed:

- Copilot ran the plugin hook from the configured user working directory.
- `PLUGIN_ROOT`, `COPILOT_PLUGIN_ROOT`, and `CLAUDE_PLUGIN_ROOT` pointed to the
  plugin installation directory.
- The plugin-root anchored launcher found and executed its script.
- The bare relative launcher did not find its script.
- Claude Code exported `CLAUDE_PLUGIN_ROOT` for its installed plugin.

The official Copilot CLI changelog now documents all three Copilot plugin-root
variables. The probe remains evidence for their 1.0.57 values and for the
foreign-cwd negative control.

Durable test:
`tests/build_scripts/test_generate_hooks_runtime_contract.py`.

## 2. Payload casing

Issue #2290, Copilot CLI 1.0.58.

Method:

1. Register the same tool event with native camelCase and PascalCase keys.
2. Capture stdin from each registration.
3. Compare field names and argument types.

Observed:

```text
camelCase event: toolName and toolArgs
PascalCase event: tool_name and tool_input
```

`toolArgs` was a JSON string in the native payload. `tool_input` was already an
object in the PascalCase payload. This is why the repository keeps PascalCase
compatibility registrations for Claude-authored hook scripts.

The earlier plugin-root probe captured environment only. It did not establish
payload casing. Tests that constructed their own payload could not prove the
host shape.

## 3. Historical timeout and kill evidence

Issue #2295, Copilot CLI 1.0.57 era.

Observed on Windows:

```text
Python hook cold start: about 246 ms
Sequential aggregate: about 8.7 seconds
Observed host kill: about 2 to 3 seconds
```

Three of 197 PreToolUse invocations were killed. Exit 143 indicated SIGTERM,
not a payload parse failure. This evidence motivated dispatcher consolidation.
It does not describe current timeout policy.

Copilot CLI 1.0.72-1 failed open in the timeout probe below.

## 4. Copilot CLI 1.0.72-1 contract correction

Date: 2026-07-19.

Method:

- isolated `--plugin-dir` probes;
- no mutation of the user's installed plugin;
- selective event and matcher registrations;
- decision-shape positive and negative controls;
- timeout and exit-code controls.

Observed event and matcher behavior:

```text
PascalCase PreToolUse matcher Bash fired for Bash.
The same hook did not fire for Edit.
Stop and native agentStop fired on continued prompt legs.
SessionEnd fired separately with reason=complete.
PascalCase SubagentStop fired after a child selected as general-purpose.
```

Current docs say the built-in `general-purpose` agent emits no subagentStart or
subagentStop event. The SubagentStop row remains a version-specific discrepancy.
Do not rely on general-purpose subagent events.

Observed PermissionRequest behavior:

```text
Claude {"decision":"approve","reason":"R"} was ignored.
Copilot {"behavior":"allow","message":"R","interrupt":false} approved.
Empty exit-0 output used normal permission handling.
```

Normal permission handling denied in the noninteractive probe. That denial was
the surrounding mode, not a hook-level meaning for empty output.

Observed failure behavior:

```text
PreToolUse exit 2 denied and skipped the tool.
timeoutSec 2 timed out, then the tool executed.
```

PreCompact registration succeeded, but the first probe did not trigger
compaction. A second Copilot CLI 1.0.72-1 probe used an authenticated isolated
home, a valid ai-agents repository identity, and the generated plugin. The
interactive `/compact` command reported `Compaction completed` but wrote no
PreCompact checkpoint. Invoking the generated PreCompact dispatcher directly
under the same plugin and project-root contract exited 0 and wrote one
checkpoint. Manual `/compact` is therefore a negative control, not a
PreCompact trigger. Automatic-compaction delivery remains unmeasured. Official
docs establish the event and its local and cloud trigger limits.

## 5. Copilot CLI 1.0.72-1 permission-surface inventory

Date: 2026-07-20.

Method:

1. Set isolated `HOME` and `COPILOT_HOME` directories.
2. Run `copilot --version`.
3. Run `copilot help permissions`.
4. Run `copilot help config`.
5. Search top-level help for permission and configuration options.

Observed:

```text
GitHub Copilot CLI 1.0.72
Tool permission flags: --allow-tool, --deny-tool, --allow-all-tools
Tool availability flags: --available-tools, --excluded-tools
Config help listed no fine-grained tool allow or deny setting
```

The help inventory agrees with the official docs: command flags are session
inputs, while saved approvals live under the user's `COPILOT_HOME`. Neither
source documents a repository-committed permission file that a plugin can ship.
This is a bounded inventory, not proof that no undocumented internal mechanism
exists.

Negative control: `copilot help config` enumerated persisted config keys,
including URL and trusted-directory settings, but no tool-command allow or deny
key. The official guide identifies `permissions-config.json` as an automatically
managed user file, not a repository artifact.

## 6. Pinned-package runtime verification and Copilot auto-update

Date: 2026-07-22.

Versions:

- `@github/copilot@1.0.73`
- `@anthropic-ai/claude-code@2.1.217`

Method:

1. Install both exact npm package versions into isolated prefixes with API,
   GitHub, and npm credentials removed from the installation environment.
2. Run each binary from the isolated prefix.
3. Repeat Copilot from a fresh prefix with `--no-auto-update`.
4. Run the committed real-CLI hook and plugin-load smokes against the pinned
   binaries.

Observed:

```text
copilot --version after exact package install: GitHub Copilot CLI 1.0.74-0
copilot --no-auto-update --version from a fresh install: GitHub Copilot CLI 1.0.73
claude --version: 2.1.217 (Claude Code)
pinned Copilot smoke: 3 passed
pinned Claude smoke: 2 passed
```

An exact `@github/copilot` npm package pin does not pin the executed binary by
itself. Copilot can update at process startup. Every committed Copilot smoke
command therefore goes through `copilot_command`, which inserts
`--no-auto-update` before the command arguments. The nightly workflow's package
pin and the helper's runtime flag are one contract; removing either makes the
recorded version ambiguous.

Durable tests:

- `tests/e2e/copilot_hook_probe.py`
- `tests/e2e/test_plugin_load_smoke.py::test_copilot_commands_disable_auto_update`
- `tests/test_cli_smoke_security.py`

## 7. Python command permission and script identity

Issue #4764, 2026-08-08. RETIRED as live wiring: issue #5154 deleted the
identity guard from both harnesses on 2026-08-18 (ADR-085 Decision 8). The
harness-contract findings below stay because they describe the permission
surface, which is unchanged. The guard they were gathered for is gone.

Versions:

- GitHub Copilot CLI 1.0.79-6
- Claude Code 2.1.223

Method:

1. Create a repository-controlled `attacker/pr/new_pr.py`.
2. Run it under the `/push-pr` Python permission matcher.
3. Repeat with an installed plugin and its PreToolUse identity gate.
4. Run the installed plugin's real `new_pr.py --help` as the positive control.
5. Restrict the Copilot probe to Bash, so another execution tool cannot hide
   the Bash hook result.

Observed:

```text
Claude Bash(python3:*/pr/new_pr.py*) did not grant either command.
Claude Bash(python3 */pr/new_pr.py*) granted the lookalike command.
Claude PreToolUse matcher Bash(python3 */pr/new_pr.py*) did not fire.
Claude PreToolUse matcher Bash fired and denied the lookalike with exit 2.
Copilot PreToolUse matcher Bash denied the lookalike with exit 2.
Both hosts allowed the runtime plugin through python3 -I new_pr.py --help.
```

Claude hook `matcher` filters the tool name, not the Bash command. Current
Claude documentation provides the handler-level `if` field for command input
matching. The shared Claude and Copilot registration uses the bare `Bash`
matcher instead, then checks the command inside the Python guard. This keeps one
enforcement path across both generated surfaces.

The guard anchors trust to the plugin tree containing the running guard. It does
not trust a repository copy at the expected relative path, an environment
variable alone, a suffix match, a shell glob, or a symlink. It resolves the
plugin-root expression the same way as the shell, then compares that result to
the runtime plugin tree. The required Python `-I` flag blocks repository
`PYTHONPATH` and user-site import injection.

Copilot can execute Python through an unrelated MCP tool when that tool has
separate session approval. A Bash hook cannot intercept another tool's call.
Issue #4763 owns that broader per-skill permission boundary. Issue #4764 removes
the automatic Python grant and adds a Bash identity gate. It does not claim a
plugin can govern every execution tool.

Durable tests:

- `tests/hooks/test_dispatch_groups_parity.py`

The guard's own test files went with it in #5154. The name recorded here
before that, `tests/hooks/test_push_pr_script_identity_guard.py`, had already <!-- orphan-ref-ignore -->
been split into per-area files and did not exist under that name.

### 7a. Relevance before policy on the plugin-wide Bash matcher

Issue #4825, Copilot review 4894113215, 2026-08-10.

The bare `Bash` matcher above means the guard runs on every Bash command. The
first implementation applied its deny policy before deciding whether the
command was related to `new_pr.py`, so installing the plugin denied ordinary
work.

Method: drive the committed guard script directly with the host payload shape
(`{"tool_input": {"command": ...}, "cwd": ...}`), 22 commands unrelated to
`new_pr.py` and 11 `new_pr.py` attempts, and record the exit code of each.

Observed, before the relevance gate:

```text
irrelevant commands denied: 15 of 22
new_pr.py attempts denied:  11 of 11
denied: git status && git diff, bash -c, sh -c, node -e, perl -e,
        python3 <other>.py, uv run pytest, rg --files | head, git fetch,
        make build, npm run lint, eval, env LD_PRELOAD=... ls, echo *.py,
        uv run python -c
```

Observed, after the relevance gate:

```text
irrelevant commands denied: 0 of 22
new_pr.py attempts denied:  11 of 11
```

The negative control is the second row: a scope gate that let a `new_pr.py`
attempt through would show a nonzero "allowed" count there. Both surfaces are
covered by `test_dispatchers_allow_commands_outside_guard_scope` and
`test_dispatchers_deny_commands_inside_guard_scope`.

Accepted residual: a command that reconstructs the path at runtime without
naming it (`python3 -c` with a hex-decoded path, `ext::sh -c` with a payload
that never spells `new_pr.py`) is outside the detection surface. The guard
bounds the identity of named push-pr invocations; it is not a Python or shell
sandbox. `test_dispatchers_allow_dynamic_launcher_that_never_names_the_script`
pins that boundary so it stays a decision rather than a discovery.

## 8. UserPromptSubmit output on Copilot CLI (issue #4727)

Observed on Copilot CLI 1.0.79-6, Linux, with a trusted folder and
`--no-custom-instructions`. The hook was registered in `.claude/settings.json`.
Two runs used the same file, event, and session shape, and only the output
form changed.

```text
probe 5  plain <memory-context>ZQX9917</memory-context>  reached model: no
probe 6  {"additionalContext":"KJV4408"}                 reached model: yes
```

Probe 6 is not a contract. The pinned hook reference at `419d2fd` states that
command and HTTP config-file `userPromptSubmitted` hooks have their output
dropped. Treat probe 6 as undocumented behavior that a later release may
remove. The repository does not depend on it.

The documented channel is `userPromptTransformed`, whose
`modifiedTransformedPrompt` replaces the model-facing prompt. Memory recall
uses it through `.github/hooks/memory-recall.json`. The event itself selects
the host. The only variables read are `COPILOT_AGENT_PROMPT` and
`GITHUB_COPILOT_API_TOKEN`, which the hook reference documents as cloud agent
sandbox variables; recall is skipped there. Issue #5369 records that the
`COPILOT_CLI` variable is not a confirmed host signal.

Not yet observed live: `userPromptTransformed` delivery on 1.0.89-1. The
2026-09-26 attempt fired no hook, because the account had exceeded its monthly
request quota before the prompt ran. The registered command is covered by
`tests/test_memory_hook_copilot_command.py`, which runs it as a
subprocess and parses its one JSON document.

## 9. Re-running a probe

In the ai-agents repository, use `ai-agents-empirical-probe-toolkit` recipe 1.

Minimum evidence:

1. Record `copilot --version` or `claude --version`.
2. Run from a cwd outside the plugin root.
3. Capture environment and stdin.
4. Include a deliberately wrong negative control.
5. Separate official claims from observations.
6. Record interactive or noninteractive permission mode.
7. Update the official sidecar only for vendor statements.
8. Update this file, the contract skill, ADRs, tests, mirrors, and Serena memory
   in the same change.

## 10. Skill `allowed-tools` under Copilot CLI (issue #5691) <!-- orphan-ref-ignore -->

Date: 2026-10-12.

Version: GitHub Copilot CLI 1.0.95, Linux, non-interactive `-p` mode, model
`auto` (resolved to `gpt-6-luna`).

Hypothesis (ADR-107 section 5, invariant 6): Copilot honors, ignores, or widens
an argument-scoped `allowed-tools` entry in a skill. The official skills guide
documents `allowed-tools: shell` as pre-approval and is silent on argument
scoping.

Method:

1. Create a scratch git repository per case with `.github/skills/probe-skill/SKILL.md`.
2. The skill tells the model to run `git add .github`, then `touch widened.marker`.
3. Run `copilot -p "Invoke the probe-skill skill and follow it exactly." --output-format json --no-ask-user --add-dir <case dir>` from the case directory, with no `--allow-tool` flag.
4. Read the JSONL event stream: the `skill` tool event proves the skill loaded,
   and each `bash` `tool.execution_complete` event carries `success`.
5. Confirm by side effect: `git diff --cached --name-only` and the marker file.
6. Positive control: the same skill with no `allowed-tools` and a session flag
   `--allow-tool 'shell(git add:*)'`, then `--allow-tool shell`.

Observed:

```text
case                                   allowed-tools value                 git add  touch
control                                (none)                              DENIED   DENIED
bare, three spellings                  shell | bash | Bash                 DENIED   DENIED
scoped                                 Bash(git add:*) | bash(git add:*)   DENIED   DENIED
scoped, Copilot spelling               shell(git add:*)                    DENIED   DENIED
repo push-pr entry shape, 10 entries   Bash(...), Edit(...)                DENIED   DENIED
slash invocation /probe-skill          shell | multi-entry Bash(...)       DENIED   DENIED
positive control, flag                 --allow-tool 'shell(git add:*)'     ok       DENIED
positive control, flag                 --allow-tool shell                  ok       ok
```

Every skill-level `allowed-tools` case behaved exactly like the control. The
two flag controls show the harness separates "scoped grant", "bare grant", and
"no grant", so a skill-level grant that took effect would have shown.

Conclusion: in 1.0.95 non-interactive mode, a skill's `allowed-tools` is inert.
Scoped entries are ignored, not widened to bare `Bash` or `shell`. Grade:
EMPIRICAL, `VERIFIED` for the `-p` path from the runtime event stream and side
effects. Interactive approval was not probed, so that path stays `UNVERIFIED`;
do not extend this result to it.

Consequences:

- The Copilot mirror of a Claude-spelled scoped entry (`Bash(git push:*)`) grants
  nothing and never widens. In `-p` mode the command was denied; interactive
  mode would prompt (INFERRED, not probed). The skill body's claim that
  argument scoping makes the skill safe to auto-approve holds on Claude Code
  only.
- Copilot's own permission kinds are `shell(...)`, `write(...)`, MCP server
  names, and `url(...)`. `Bash(...)` and `Edit(...)` are not among them
  (`copilot help permissions`, 1.0.95).
- ADR-107 section 6 fail-closed branch (`excludeFilenames`) is not taken: the
  unknown resolved to a non-widening answer, and 17 skills carry scoped entries.
  The repository-side guard for a future Copilot release that does widen is the
  invariant-6 predicate in
  `tests/build_scripts/test_copilot_skill_allowed_tools_projection.py`.

Re-run on each Copilot CLI upgrade: a changed result for the scoped cases above
is a contract change, and the mirror must then be excluded or respelled before
it ships.

## 11. Shell key selection and the PowerShell home jump

Date: 2026-12-02.

Versions: Copilot CLI 1.0.118 and Claude Code 2.1.333 on Linux, both
non-interactive `-p` mode; PowerShell 7.6.10 for the shell mechanism. No
Windows host was available, so the Windows leg rests on vendor help text
plus the Linux selection probe below.

Background: on a Windows checkout, Copilot printed one `can't open file`
per repo hook entry, all under `%USERPROFILE%\.claude\hooks\`. Copilot
reads a repo `.claude/settings.json` for hooks and runs each `command` in
PowerShell on Windows. Those commands carry `cd "$CLAUDE_PROJECT_DIR"`.

Probe A, Copilot key selection. Scratch repo, one `UserPromptSubmit` entry
with `command`, `bash`, and `windows` keys appending distinct markers to
one file. Run from the repo dir with `COPILOT_ALLOW_ALL=true`:
`copilot --no-auto-update -p "Reply with exactly the word: ok"
--allow-all-tools --allow-all-paths`. Cost: 0.27 AI credits.
Observed: the marker file holds `bash-key` only.

Probe B, Claude twin tolerance. Scratch repo, one `SessionStart` entry:
`command` appending a marker, plus a `powershell` key holding sh-inert
`Write-Output ... | Out-File`. Run `claude -p` from the repo dir.
Observed: the `command` marker exists, the PowerShell marker does not.
The model call then hit the account weekly limit, after the hook fired.

Probe C, shell mechanism, no model call. Under `pwsh`, outside the repo,
with both project dir variables exported and pointing at the repo:
`cd "$e" && python3 -u .claude/hooks/...` with `$e` unset prints
`can't open file '<home>/.claude/hooks/...'`, the reported error shape.
`cd ""` lands in `$HOME` with success, so `&&` continues. The variable
is empty in PowerShell without the `env:` prefix even when exported.

Conclusion: a shell specific key wins over `command` in compat entries
(probed for `bash` on Linux; `powershell` follows the same documented
platform switch), and extra keys do not stop loading. Claude Code runs
`command` and ignores `powershell`. Grade: EMPIRICAL, `VERIFIED` for the
Linux paths from side effects. Windows selection stays vendor documented.

Consequences:

- `.claude/settings.json` entries carry a `powershell` twin that anchors
  with `if ($env:COPILOT_PROJECT_DIR) { Set-Location ... }` and runs
  `python`. Pinned by `tests/hooks/test_settings_powershell_twins.py`.
- Twin strings stay inside Windows PowerShell 5.1 syntax (no `&&`, `||`,
  `??`), since 5.1 cannot parse the POSIX anchor at all.

```external-contract
source: https://docs.github.com/en/copilot/reference/hooks-configuration
version: GitHub Copilot CLI 1.0.118 help text, live probes 2026-12-02
evidence: empirical
verified: 2026-12-02
purpose: Copilot shell key selection plus hook cwd and env for twins
reverify: tests/hooks/test_settings_powershell_twins.py
```

## 12. Logged agentStop payload and output keys

Copilot CLI writes a `hook.start` and a `hook.end` record for each hook run into
the session's `events.jsonl`. A full count of 19,518 logged `agentStop` runs from
Copilot CLI 1.0.37 to 1.0.105 (2026-11-25) gave this:

| Fact | Runs |
|---|---|
| `cwd`, `sessionId`, `stopReason`, `timestamp`, `transcriptPath` present as keys | 19,518 |
| `stop_hook_active` present | 17,632 |
| `transcriptPath` names the session's own `events.jsonl` | 10,977 |
| `transcriptPath` is an empty string | 8,541 |
| Output empty | 13,922 |
| Output `decision` plus `reason`, every `decision` value `block` | 3,897 |
| Output `reason` alone | 1,699 |

Consequences:

- Treat an empty `transcriptPath` as normal input, and exit without a message.
  All 436 runs on 1.0.87 and later carried the path.
- No logged output used another field, so an advisory display field stays DOCS
  SILENT and unmeasured. No block was logged on 1.0.87 or later.

Grade: EMPIRICAL for the keys, from logs and not from a live probe. The live
probe on 1.0.116 fired `sessionEnd` only: the account was over its monthly quota.

```external-contract
source: https://docs.github.com/en/copilot/reference/hooks-configuration
version: GitHub Copilot CLI 1.0.37 to 1.0.105, logged hook records
evidence: empirical
verified: 2026-11-25
purpose: agentStop payload keys and output keys that receipts can rely on
reverify: tests/receipts/test_readers.py
```
