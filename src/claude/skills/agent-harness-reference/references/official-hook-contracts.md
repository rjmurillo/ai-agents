# Official Hook Contracts

Updated: 2026-12-31

This sidecar pins the official sources used by `agent-harness-reference`.
Future agents should refresh these sources, not repeat an open-ended search.

## Source priority

1. Current vendor reference pages.
2. Pinned vendor source commits for reproducibility.
3. Official CLI changelog for version transitions.
4. Versioned local probes for docs-silent or disputed runtime behavior.
5. DeepWiki only as a secondary repository index.

DeepWiki found changelog evidence in `github/copilot-cli`, but no public hook
runtime implementation for permission output, exit handling, timeout behavior,
or cloud execution. Do not cite DeepWiki as the authority for those rows.

DeepWiki cross-check:
<https://deepwiki.com/search/crosscheck-the-repository-for_89942bc1-641b-4aa2-bc9a-2f090ddd30fb>

## GitHub Copilot CLI

### Primary sources

- Current hook reference:
  <https://docs.github.com/en/copilot/reference/hooks-reference>
- Pinned hook reference source:
  <https://github.com/github/docs/blob/0b02cd6336f4eebda1e409b45a89dab5c2193d9a/content/copilot/reference/hooks-reference.md>
- Pinned hook reference source for the `userPromptSubmitted` and
  `userPromptTransformed` output rows (refreshed for issue #4727):
  <https://github.com/github/docs/blob/419d2fdffc6188147565196fe9225be3c951fa6f/content/copilot/reference/hooks-reference.md>
- Current cloud hook guide:
  <https://docs.github.com/en/copilot/how-tos/copilot-on-github/customize-copilot/customize-cloud-agent/use-hooks>
- Pinned cloud hook guide source:
  <https://github.com/github/docs/blob/3af7cb3042ac2f16645785e9f6dc89922d5e5588/content/copilot/how-tos/copilot-on-github/customize-copilot/customize-cloud-agent/use-hooks.md>
- Current plugin reference:
  <https://docs.github.com/en/copilot/reference/copilot-cli-reference/cli-plugin-reference>
- Current permission guide:
  <https://docs.github.com/en/copilot/how-tos/copilot-cli/use-copilot-cli/allowing-tools>
- Current configuration guide:
  <https://docs.github.com/en/copilot/how-tos/copilot-cli/set-up-copilot-cli/configure-copilot-cli>
- Pinned Copilot CLI changelog:
  <https://raw.githubusercontent.com/github/copilot-cli/fd24cea5cb11da4e630485ff2d9269318b8c2a4e/changelog.md>

### Configuration contract

| Question | Official answer | Source |
|---|---|---|
| Repository hook files | `.github/hooks/*.json` | Hook reference, Hooks locations |
| User hook files | `~/.copilot/hooks/*.json`, or `$COPILOT_HOME/hooks/*.json` | Hook reference, Hooks locations |
| Repository settings | `.github/copilot/settings.json`, `.github/copilot/settings.local.json`, `.claude/settings.json`, `.claude/settings.local.json` | Hook reference, Hooks locations |
| User settings | `~/.copilot/settings.json` | Hook reference, Hooks locations |
| Plugin hooks | plugin `hooks.json` or `hooks/hooks.json` | Hook reference, Hooks locations |
| Policy hooks | `/etc/github-copilot/policy.d/*.json`, Windows policy directory, or Windows Registry | Hook reference, Policy hooks |
| File wrapper | `{"version":1,"hooks":{...}}` | Hook reference, Hook configuration format |
| Command fields | `bash`, `powershell`, `command`, `cwd`, `env`, `timeout`, `timeoutSec`, optional `type` | Hook reference, Command hooks |
| Other hook types | HTTP hooks; sessionStart prompt hooks | Hook reference, HTTP hooks and Prompt hooks |

The hook reference says sources load in order "policy, then user, then project,
then plugins," but its bullet list places repository files before user files.
The docs conflict on exact precedence. All entries are combined and run. Do
not depend on cross-source precedence without a targeted probe.

The command-hook table defines `cwd` as relative to the repository root or
absolute. It does not promise the plugin directory as the working directory.
Anchor plugin files through a plugin-root variable.

### Permission controls

GitHub documents these Copilot CLI permission surfaces:

| Surface | Scope | Persisted |
|---|---|---|
| `--allow-tool`, `--deny-tool`, `--allow-all-tools` | Current CLI session | No |
| Interactive tool approval for the current location | User configuration, keyed by repository root or working directory | `permissions-config.json` under `COPILOT_HOME` |
| Trusted directories | User configuration | `config.json` under `COPILOT_HOME` |
| URL approvals | User configuration | `settings.json` under `COPILOT_HOME` |

The official permission and configuration guides document no repository-committed
file for fine-grained tool allow or deny rules. Status: DOCS SILENT on any
additional repo policy surface. Do not infer that a plugin can ship session flags
or user-global approvals. The 1.0.72-1 help inventory in `probe-evidence.md`
found no additional configuration key.

Sources: GitHub permission guide, Persisted permissions and Allowing or denying
permission for specific tools; configuration guide, Setting allowed tools.

### Skill `allowed-tools` <!-- orphan-ref-ignore -->

The official skills guide lists `allowed-tools` in a skill's `SKILL.md`
frontmatter as the tools Copilot may use without asking, with `shell` as its
example, and warns that pre-approving shell removes the confirmation step.
Status: DOCS SILENT on argument-scoped entries such as `Bash(git push:*)` and on
the `Bash(...)` and `Edit(...)` spellings. The `copilot help permissions`
kinds are `shell(...)`, `write(...)`, MCP server names, and `url(...)`.

Runtime behavior: `probe-evidence.md` section 10 found Copilot CLI 1.0.95 grants
nothing from a skill's `allowed-tools` in `-p` mode, bare or scoped. Do not read
the docs example as a measured grant.

Source: GitHub Docs, Adding agent skills for GitHub Copilot CLI
(<https://docs.github.com/en/copilot/how-tos/copilot-cli/customize-copilot/add-skills>),
read 2026-10-12.

### Exact native events

The official table lists 14 native events:

```text
agentStop
errorOccurred
notification
permissionRequest
postToolUse
postToolUseFailure
preCompact
preToolUse
sessionEnd
sessionStart
subagentStart
subagentStop
userPromptSubmitted
userPromptTransformed
```

Source: hook reference, Hook events.

Documented compatibility aliases include:

- `agentStop` / `Stop`
- `errorOccurred` / `ErrorOccurred`
- `postToolUse` / `PostToolUse`
- `postToolUseFailure` / `PostToolUseFailure`
- `preCompact` / `PreCompact`
- `preToolUse` / `PreToolUse`
- `sessionEnd` / `SessionEnd`
- `sessionStart` / `SessionStart`
- `subagentStop` / `SubagentStop`
- `userPromptSubmitted` / `UserPromptSubmit`

PascalCase compatibility payloads use snake_case fields. Native camelCase
events use camelCase fields.

The built-in `general-purpose` agent does not emit subagentStart or
subagentStop. Other built-in YAML agents and custom agents do. Source: hook
reference, subagentStart.

### Matchers

Native matchers are optional regular expressions compiled as
`^(?:PATTERN)$`, so the full value must match. Invalid regular expressions skip
the hook entry.

Native matcher targets:

| Event | Target |
|---|---|
| notification | `notification_type` |
| permissionRequest | `toolName` |
| postToolUse | `toolName` |
| preCompact | `trigger` |
| preToolUse | `toolName` |
| subagentStart | `agentName` |

PascalCase PreToolUse and PermissionRequest use Claude-format matcher
semantics. Literals and `|` alternations match Claude tool names. Other
patterns are case-sensitive whole-name regular expressions.

Source: hook reference, Claude-format matchers and Matcher filtering.

Official changelog transitions:

- 1.0.44: fixed ignored `preToolUse.matcher`.
- Later release: PostToolUse matchers are honored.
- Later release: Claude-format PreToolUse and PermissionRequest tool matchers
  such as `Bash`, `Read`, and `*` fire correctly.

Source: pinned Copilot CLI changelog.

### PreToolUse output and failure

Documented top-level output:

```json
{
  "permissionDecision": "allow",
  "permissionDecisionReason": "Reason",
  "modifiedArgs": {}
}
```

`permissionDecision` accepts `allow`, `deny`, or `ask`.
`permissionDecisionReason` is required for deny.
`modifiedArgs` replaces the original tool arguments.

Command PreToolUse failures:

| Outcome | Contract |
|---|---|
| exit 0 with valid JSON | JSON controls the call |
| exit 2 | deny |
| other nonzero or crash | deny |
| timeout | fail open |
| malformed exit-0 JSON | ignored, default permission flow |
| empty exit-0 output | no hook decision |

HTTP PreToolUse network errors, non-2xx responses, and timeouts fail open.

Source: hook reference, PreToolUse decision control, fail behavior note, and
Exit codes for command hooks.

Top-level `decision: "deny"` is not the documented PreToolUse shape. The
`decision` field is documented for agentStop and subagentStop only.

### PermissionRequest output and failure

Documented output:

```json
{
  "behavior": "allow",
  "message": "Reason",
  "interrupt": false
}
```

`behavior` accepts only `allow` or `deny`. Empty output falls through to normal
permission handling. Exit 2 denies. The PermissionRequest section says stderr
is ignored on its exit-2 path.

`behavior: "ask"` is not valid. A translated Claude `ask` must emit nothing.

Source: hook reference, PermissionRequest decision control.

### Stop output

agentStop and subagentStop use:

```json
{
  "decision": "block",
  "reason": "Prompt for the next turn"
}
```

`block` forces another turn. Omitting `decision` permits completion. Current
Claude Code uses the same top-level `decision` and `reason` shape, so a shared
Stop producer needs no harness-specific adapter.

Sources: GitHub Copilot hook reference, agentStop / subagentStop decision
control; Claude Code hooks reference, Stop decision control. Display field: see "Stop display field".

The command-hook parser removes progress lines, concatenates all remaining
stdout, and performs one `JSON.parse`. Two final JSON objects concatenate into
invalid JSON and are ignored. A dispatcher must merge structured outputs into
one object or keep hooks as separate host registrations.

Source: hook reference, Progress messages.

### Other output fields

| Event | Documented output |
|---|---|
| PostToolUse | `modifiedResult`, `additionalContext` |
| Notification | `additionalContext` |
| UserPromptTransformed | `modifiedTransformedPrompt` |
| SessionStart | `additionalContext` |
| SubagentStart | `additionalContext` |
| PostToolUseFailure exit 2 | stdout is appended as `additionalContext` |
| PreCompact | DOCS SILENT: no config-file output field is documented |
| UserPromptSubmitted / UserPromptSubmit | DROPPED: command and HTTP config-file output is dropped; `modifiedPrompt` is SDK-only |

`suppressOutput` is not present in the official config-file hook reference.
It appears in implementation-only SDK types. Status: DOCS SILENT for config
files. Do not use it in strict plugin hooks.

Repository consequence: the generated adapter emits `additionalContext` for
successful PostToolUse observers. It discards SessionStart and PreCompact stdout
because current producers include branch-controlled repository prose that must
not reach model-visible channels. Direct rollback commands suppress both stdout
and stderr while retaining producer side effects. It also discards
UserPromptSubmit stdout and stderr in dispatcher and direct rollback modes
because the host drops config-file output for that event and stderr reach is
docs silent. Memory recall reaches Copilot through a direct repository
registration instead: `.github/hooks/memory-recall.json` registers
`userPromptTransformed` and appends the recall block through
`modifiedTransformedPrompt`. That is a reviewed exception to the
branch-controlled prose policy, recorded in ADR-068 (issue #4727).
PostToolUseFailure remains a direct host registration so exit-2 stdout keeps its
documented recovery-context behavior. Unclassified events also remain direct
until reviewed. Partial output from failed consolidated observers is discarded
by repository policy, not by the host contract. Whether stderr enters model
context remains DOCS SILENT.

### Exit codes and stderr

| Exit | Official behavior |
|---|---|
| 0 | Parse stdout as hook output JSON |
| 2 | Warning and continue by default; deny for PreToolUse and PermissionRequest; PostToolUseFailure converts stdout to context |
| Other nonzero | Log and fail open, except PreToolUse denies |
| Timeout | Fail open for every event, including policy PreToolUse |

The general exit table says exit-2 stderr is surfaced to the user. The
PermissionRequest section says stderr is ignored for its exit-2 path.
Whether stderr enters model context is DOCS SILENT.

Source: hook reference, Exit codes for command hooks.

### Cloud agent

Cloud agent:

- loads only `.github/hooks/*.json`;
- requires the hook file on the default branch;
- runs in an ephemeral Linux sandbox;
- honors only `bash`, with `command` as fallback;
- pre-approves tools, so PermissionRequest is ineffective;
- does not fire notification;
- fires PreCompact only for automatic compaction;
- treats PreToolUse `ask` as deny;
- does not load user settings, repository settings, or installed plugins.

Sources: hook reference, Cloud agent execution environment and Hook events;
cloud hook guide, default-branch requirement.

### Plugin-root variables

The official Copilot CLI changelog states:

> Plugin hooks receive PLUGIN_ROOT, COPILOT_PLUGIN_ROOT, and
> CLAUDE_PLUGIN_ROOT env vars with the plugin's installation directory.

Source: pinned Copilot CLI changelog.

The hook reference does not list these variables in its cloud environment
table, which is expected because installed plugins do not run in cloud agent.

## Claude Code

### Primary source

- Current hooks reference: <https://code.claude.com/docs/en/hooks>

The page is live vendor documentation. No pinned public source commit was
available in this research set. Refresh the live page when Claude Code changes.

### Exact documented event set

The official table lists 35 events. Here they are, grouped by the effect of exit 2:

| Effect of exit 2 | Events |
|---|---|
| Blocks the action | PreToolUse, UserPromptSubmit, UserPromptExpansion, PreSkillShellCommand, Stop, SubagentStop, TeammateIdle, TaskCreated, TaskCompleted, ConfigChange (except `policy_settings`), PostToolBatch, PreCompact, PreModelSwitch, Elicitation, ElicitationResult |
| Any non-zero code fails the operation | WorktreeCreate; WorktreeRemove if the directory still exists |
| Blocks nothing, shows stderr to Claude | PostToolUse, PostToolUseFailure |
| Blocks nothing, shows stderr to the user only | SubagentStart, SessionStart, SessionEnd, CwdChanged, FileChanged, PostCompact, PostModelSwitch |
| Not read as a decision | PermissionRequest: deny through the JSON `decision` object |
| Stderr goes to the debug log | DirectoryAdded |
| Ignored | PermissionDenied, Notification, Setup, InstructionsLoaded, StopFailure, Interrupt, MessageDisplay |

Source: Claude Code hooks reference, Hook lifecycle.

### Exit codes

| Exit code | Effect |
|---|---|
| 0 | Success. If stdout is one schema-valid JSON object, its fields decide. Elicitation and ElicitationResult apply `hookSpecificOutput` at this code only |
| 2 | Blocks on an event that can block. Claude Code still reads schema-valid JSON: a blocking decision's reason replaces stderr, and `permissionDecision: "allow"` does not unblock |
| Any other | Non-blocking error, and the action proceeds. Schema-valid JSON on stdout still decides |

`"onFailure": "block"` on a `command`, `http`, or `mcp_tool` handler makes a
failure or a timeout block the action (v2.1.295 or later; v2.1.328 or later for
`mcp_tool`). It covers a hook that cannot start. It has no effect on Stop, SubagentStop,
TaskCompleted, and TeammateIdle hooks, or on command hooks that set `async` or `asyncRewake`.

Missing scripts: on Stop, SubagentStop, TaskCompleted, TeammateIdle, and a
plugin's UserPromptSubmit, blank stdout with `No such file` or `can't open` on
stderr makes exit 2 a non-blocking error. Other events have no such exception, so
a Python hook whose path is wrong exits 2 and blocks a project UserPromptSubmit
or a PreCompact.

Source: Claude Code hooks reference, Exit code output, Exit code 2 behavior per
event, and Block the action when a hook fails.

### Where exit-0 output goes

Plain stdout reaches Claude on SessionStart, UserPromptSubmit,
UserPromptExpansion, and PostModelSwitch only. PreCompact stdout becomes
instructions for the compaction summary. Claude never sees stderr from a hook
that exits 0; it goes to the debug log. `systemMessage` shows the user a warning,
but some events discard it, including PreCompact, PostCompact, SessionEnd, Setup,
and Notification.

Source: Claude Code hooks reference, Exit code 0 and JSON output.

### PostToolUseFailure input

Claude Code sends a top-level `error` string and `is_interrupt` boolean in
addition to the common tool fields. The current reference says the error text
varies by tool and directs consumers to key on `tool_name`, `is_interrupt`, and
the `Exit code N` first line rather than treating the remaining display text as
a stable format.

Repository consequence: a failure observer reads `error` only after confirming
`hook_event_name == "PostToolUseFailure"`, and ignores interrupted calls. It
must not infer failure from words inside successful PostToolUse output.

Source: Claude Code hooks reference, PostToolUseFailure input.

### PostToolUseFailure output

Claude Code accepts an event-specific `additionalContext` string inside
`hookSpecificOutput`:

```json
{
  "hookSpecificOutput": {
    "hookEventName": "PostToolUseFailure",
    "additionalContext": "Additional information about the failure for Claude"
  }
}
```

Repository consequence: a failure observer emits this structured output and
returns exit 0. It does not use exit 2 or stderr for advisory context.

Source: Claude Code hooks reference, PostToolUseFailure decision control.

### PreToolUse deny

Claude Code documents:

```json
{
  "hookSpecificOutput": {
    "hookEventName": "PreToolUse",
    "permissionDecision": "deny",
    "permissionDecisionReason": "Reason"
  }
}
```

Exit 2 blocks the tool call and sends stderr to Claude. Top-level `decision` is
deprecated for this event: `"block"` maps to a deny, and the reference names no
`"deny"` value. This differs from Copilot's top-level `permissionDecision` object.

Source: Claude Code hooks reference, How a hook resolves and Exit code 2
behavior.

### Stop output

Claude Code documents the same top-level Stop decision used by Copilot:

```json
{
  "decision": "block",
  "reason": "Must be provided when the harness is blocked from stopping"
}
```

Omitting `decision` allows Stop. Shared Stop producers can emit this shape on
both harnesses.

Source: Claude Code hooks reference, Stop decision control.

### Stop display field and reply text

For Claude Code `Stop`, `systemMessage` shows text to the user without a block. With
`async: true` it goes to Claude on the next turn instead.
Some other events discard it, such as Notification and SessionEnd. For Copilot `agentStop` a display field is
DOCS SILENT. The reference names only `decision` and `reason`, and no probe
tested another field. Do not rely on one. See section 12 of [probe-evidence.md](probe-evidence.md).

The Claude Code Stop payload carries `last_assistant_message`, the text of the
reply. Prefer it to the last transcript record: Claude Code writes the
transcript asynchronously, so the file can lag behind the event.

Source: Claude Code hooks reference, Stop input and JSON output.

### Matcher contract

Claude matchers are event-specific. For tool events, a literal or `|`
alternation matches exact tool names. Patterns with other characters use an
unanchored JavaScript regular expression unless authors add `^` and `$`.
Current Claude Code also supports handler-level `if` conditions for command
arguments, such as `Bash(rm *)`.

Source: Claude Code hooks reference, Matcher patterns and How a hook resolves.

## Refresh procedure

1. Fetch the current primary page.
2. Compare it with the pinned source or the prior sidecar row.
3. Check the official CLI changelog for the version that introduced the delta.
4. Probe only runtime behavior that remains docs silent or contradicts docs.
5. Update this sidecar, `SKILL.md`, probe evidence, ADRs, tests, generated
   mirrors, and Serena memory in one change.
