# Skill Output Structure and Packaging

## Frontmatter Requirements

Skills must use only these allowed frontmatter properties. The Spec column marks
fields defined by the [agentskills.io specification](https://agentskills.io/specification).
Other rows are Claude Code or repository extensions. A strict client for the
open standard may ignore them.

| Property | Required | Spec | Description |
|----------|----------|------|-------------|
| `name` | Yes | Yes | 1-64 chars: lowercase letters, digits, hyphens. No leading, trailing, or consecutive hyphens. Must equal the directory name |
| `description` | Yes | Yes | 1-1024 chars, hard limit. Say what the skill does and when to use it. No angle brackets |
| `license` | No | Yes | MIT, Apache-2.0, or the name of a bundled license file |
| `compatibility` | No | Yes | 1-500 chars. Environment needs beyond python3 and the standard library: intended product, system packages, network access. Omit it when a skill needs only those |
| `allowed-tools` | No | Yes (experimental) | Tools Claude may use without asking while the skill is active. It blocks nothing: use `disallowed-tools` or a deny rule for that. Spec form is a space-separated string (`Bash(git:*) Read`). Claude Code also accepts a comma-separated string or a YAML list; both deviate from the spec form only |
| `metadata` | No | Yes | Custom fields (version, author, domains, etc.). The spec expects string values; nested values are a repository deviation |
| `model` | No | No | Omit to inherit the harness default. If pinned, only a bare alias pricing below the default (`haiku`) is allowed; a versioned id is rejected. |
| `model-rationale` | No | No | Required when `model` is set; one line justifying the pin. |
| `context` | No | No | Set to `fork` for isolated sub-agent context |
| `agent` | No | No | Subagent when `context: fork`: built-in (`Explore`, `Plan`, `general-purpose`) or custom |
| `background` | No | No | With `context: fork`, `false` waits for the result in the same turn (default: `true`) |
| `hooks` | No | No | Lifecycle hooks, keyed by event name. See [Hooks Integration](#hooks-integration) |
| `user-invocable` | No | No | `false` hides the skill from the slash menu. Use it for background knowledge (default: `true`) |
| `disable-model-invocation` | No | No | `true` lets only the user start the skill. Use it for a workflow with side effects (default: `false`) |
| `disallowed-tools` | No | No | Tools Claude Code denies while the skill is active |
| `when_to_use` | No | No | More trigger text. Claude Code appends it to `description` and cuts the pair at 1,536 characters in the skill listing |
| `argument-hint`, `arguments` | No | No | Autocomplete hint, and names for positional arguments |
| `effort`, `paths`, `shell` | No | No | Effort level, globs that activate the skill, and the shell for inline commands |
| `version` | No | No | SemVer string. A repository field that Claude Code ignores |
| `size-exception` | No | No | Repository opt-out of the line limit |

claude.ai uploads, the Skills API, and the strict packaging script accept only the
rows marked Yes in the Spec column. One other field makes them reject the skill, so
remove those fields from the copy you upload. `package_skill.py` names them. Source:
[Using skill frontmatter outside Claude Code](https://code.claude.com/docs/en/skills).

**Basic Example:**

```yaml
---
name: my-skill
description: What this skill does and when to use it
license: MIT
user-invocable: true
metadata:
  version: 1.0.0
  author: your-name
---
```

**Advanced Example (with forked context and hooks):**

```yaml
---
name: isolated-analyzer
description: Runs analysis in isolated context with validation hooks
license: MIT
context: fork
agent: Explore
user-invocable: true
allowed-tools:
  - Read
  - Glob
  - Grep
hooks:
  PreToolUse:
    - matcher: "Bash"
      hooks:
        - type: command
          command: '"${CLAUDE_PROJECT_DIR}"/.claude/skills/isolated-analyzer/scripts/validate.sh'
metadata:
  version: 1.0.0
---
```

**Field Details:**

| Field | Values | Notes |
|-------|--------|-------|
| `context` | `fork` | Creates isolated sub-agent with separate conversation history |
| `agent` | `Explore`, `Plan`, `general-purpose`, or a custom subagent name | Only valid when `context: fork` |
| `user-invocable` | `true`, `false` | `false` hides from slash menu but Claude can still auto-invoke |
| `hooks` | Object | See [Hooks Integration](#hooks-integration) section |

---

## Skill Output Structure

```
~/.claude/skills/{skill-name}/
├── SKILL.md                    # Main entry point (required)
├── references/                 # Deep documentation (optional)
│   ├── patterns.md
│   └── examples.md
├── assets/                     # Templates (optional)
│   └── templates/
└── scripts/                    # Automation scripts (optional)
    ├── validate.py             # Validation/verification
    ├── generate.py             # Artifact generation
    └── state.py                # State management
```

### Scripts Directory

Scripts enable skills to be **agentic** - capable of scoped unattended operation with fast-fail checks and independent postcondition checks.

| Category | Purpose | When to Include |
|----------|---------|-----------------|
| **Validation** | Verify outputs meet standards | Skill produces artifacts |
| **Generation** | Create artifacts from templates | Repeatable artifact creation |
| **State Management** | Track progress across sessions | Long-running operations |
| **Transformation** | Convert/process data | Data processing tasks |
| **Calculation** | Compute metrics/scores | Scoring or analysis |

**Script Requirements:**

- Python 3.x with standard library only (graceful fallbacks for extras)
- `Result` dataclass pattern for structured returns, where a script produces structured output
- Exit codes follow the repo convention: 0=success, 1=logic error, 2=config error, 3=external error, 4=auth error (see [script-design-rules.md](script-design-rules.md))
- Fast-fail check, plus an independent postcondition check where the outcome can be checked independently
- Documented in SKILL.md with usage examples

See: [script-integration-framework.md](script-integration-framework.md)

### Hooks Integration

A skill's frontmatter can register Claude Code hooks for validation, logging, and safety:

```yaml
---
name: secure-skill
hooks:
  PreToolUse:
    - matcher: "Bash"
      hooks:
        - type: command
          command: 'python3 "${CLAUDE_PROJECT_DIR}/.claude/skills/secure-skill/scripts/validate_input.py"'
          onFailure: "block"
  PostToolUse:
    - matcher: "Write"
      hooks:
        - type: command
          command: 'python3 "${CLAUDE_PROJECT_DIR}/.claude/skills/secure-skill/scripts/log_output.py"'
          once: true
  Stop:
    - hooks:
        - type: command
          command: 'python3 "${CLAUDE_PROJECT_DIR}/.claude/skills/secure-skill/scripts/cleanup.py"'
---
```

A hook runs in the session's working directory, not in the skill folder, so a relative
path such as `./scripts/x.py` breaks. In a project skill, start the path with
`${CLAUDE_PROJECT_DIR}`, as the examples here do. In a plugin skill, start it with the plugin root:
`${CLAUDE_PLUGIN_ROOT}` in Claude Code, `${COPILOT_PLUGIN_ROOT}` in Copilot CLI.

**Lifetime:** Claude Code registers the hooks when the skill starts. They stay until the
session ends or `/clear` or `/resume` leaves the conversation. A `Stop` hook runs each
time Claude finishes a response, not when the skill is done.

**Common events** (Claude Code documents 35, and any of them works here):

| Hook | When it runs | Use case |
|------|--------------|----------|
| `PreToolUse` | Before a tool call | Input validation, security checks |
| `PostToolUse` | After a tool call succeeds | Output logging, feedback to Claude |
| `Stop` | When Claude finishes a response | State persistence, a check before the turn ends |

**Hook configuration:**

| Field | Description |
|-------|-------------|
| `matcher` | Tool name only: `Bash`, `Edit\|Write`, or a regular expression |
| `if` | One permission rule that filters by argument, such as `"Bash(python*)"`. Tool events only. The match is best-effort, so the script checks the command too |
| `type` | `command`, `http`, `mcp_tool`, `prompt`, or `agent`. Some events take fewer types. Claude Code skips a `prompt` or `agent` hook there, but on `PreSkillShellCommand` it blocks each matched command. `validate-skill.py` checks the pair |
| `command` | Shell command to run (for `type: command`) |
| `onFailure` | `"block"` makes a crash or a timeout block the action |
| `once` | If `true`, Claude Code removes the hook after its first successful run. It works only in skill frontmatter |

The hook script reads one JSON object from stdin, with `tool_name` and `tool_input` in it.
Exit 2 blocks the call and sends stderr to Claude. Exit 1 with no JSON does not block
unless `onFailure` is `"block"`. Do not put
untrusted tool input into a shell command string.

**When to use hooks:** use one for a rule that must hold every time. Prose in `SKILL.md`
is a request that Claude can miss.

| Scenario | Hook | Example |
|----------|------|---------|
| Validate script inputs | PreToolUse | Check parameters before a `python` call |
| Log generated artifacts | PostToolUse | Record files that the Write tool created |
| Security gate | PreToolUse | Block dangerous bash commands |
| Save state | Stop | Write progress after each response |

### Example: Script Validation Hook

This hook checks the `python` and `python3` commands of a skill and lets other Bash calls
pass. `Bash(python *)`, with a space, would miss `python3`:

```yaml
hooks:
  PreToolUse:
    - matcher: "Bash"
      hooks:
        - type: command
          if: "Bash(python*)"
          command: 'python3 "${CLAUDE_PROJECT_DIR}/.claude/skills/my-skill/scripts/check_params.py"'
          onFailure: "block"
```

A gate with `onFailure: "block"` also blocks when it is broken. Give its users two ways out: let the
script honor a `SKIP_<GATE>_GATE` variable, and name
`claude --settings '{"disableAllHooks": true}'` in its header for a script that cannot start.
Show each bypass with a JSON `systemMessage`. On an event that discards it, write a log record.

Do not end a validation command with `|| true`. It turns every failure into exit 0, so the
hook never blocks.

Source: [Claude Code hooks reference](https://code.claude.com/docs/en/hooks).
