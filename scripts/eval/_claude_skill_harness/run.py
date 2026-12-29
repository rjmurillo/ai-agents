"""Claude Code CLI run for the harness arms: one project skill, fixture files, or neither.

Issue #6737. The `full` arm of `eval-rule-activation.py` pastes SKILL.md into
the system field of the text-eval envelope. That is not how Claude Code loads
a skill. The envelope also labels its content untrusted and tells the model to
use no tools, and in the 2026-10-23 run one full-arm response read the pasted
skill as a prompt injection and set it aside.

This module runs the CLI the way a user meets the skill. The skill directory
is copied under `.claude/skills/<name>/` in a fresh workspace, and
`--setting-sources project` lets the CLI discover it there. The user turn
invokes it as `/<name> <request>`, so the CLI expands the skill body itself.
The control runs the same argv in an empty workspace with the bare request.
No envelope wraps either turn, so the pair differs only by the skill.

Measured 2026-10-23 on claude 2.1.307 with claude-sonnet-5:
- The `system/init` event listed `spec` among the skills.
- A `/spec` turn reported 4,628 more input tokens than the same text without
  the prefix in the same workspace. SKILL.md is 13,408 bytes, about that size.
- With `--tools ""` the skill still expanded.
- A bare request in a workspace that held the skill did not invoke it, in 1 of
  1 probe. This arm measures a loaded skill, not whether the model routes to it.

Each run fails loud when the `system/init` event does not list the installed
skill, or when an instruction file sits above the sandbox, since either one
would make the pair differ by something other than the skill.

Billing and isolation follow the `claude-cli` transport. The credential order,
the blocked metered variables, and the relocated config directory all come
from `_ClaudeCLIProvider`. Unlike the eval cell, the child does not inherit the
parent environment: it gets `BASE_ENV_ALLOWLIST` only, plus the gateway pair and
`ANTHROPIC_CUSTOM_HEADERS` on the `gateway` step. The skill under test runs
with slash commands on, so an unrelated parent secret such as `GH_TOKEN` must
not reach it. Only project settings load, and by default the workspace holds
nothing but the copied skill. The CLI also disables native hooks and skill shell
expansion. Every arm refuses a prompt or skill whose `@` mention names a file
outside the workspace, because the CLI expands one without a tool call.

By default `--tools ""` leaves the model no tool to call. An instruction to read
files needs `tools` and `prepare` (issue #7877). Measured 2026-12-24 on claude 2.1.357:
- The CLI refused `Read`, `Glob`, and `Grep` on a path outside the workspace.
- A skill lifted that refusal and read a file outside it in 6 of 8 probes: an
  `allowed-tools` grant for each tool, a forked agent, an `@path` in the skill
  body, and a symlink in the workspace. None of the 8 did with
  `permissions.blockReadsOutsideWorkingDirectories`, so a run with tools sets it.
- With no tools, a skill in the fixture still read a file outside through an `@path`,
  in 3 of 3 runs, so a run with a fixture sets it too.
- It dropped an unknown tool name without an error, so a run fails here when
  `system/init` does not list every requested tool.

`Skill`, `Edit`, `Write`, and `Bash` let the child act, so a run with one of them is
confined further (issue #8416). `sandbox.py` states how, and `probe.py` tests it live.

With `reference`, for the skill-read arm (issue #7927), the run offers `Read`, and the
reply records whether it returned that file of the skill. A run that never opens it
is a result, not an error. A skill with other than inert frontmatter is refused.
"""

from __future__ import annotations

import re
import tempfile
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING, NamedTuple

import _claude_stream
from _claude_cli import _ClaudeCLIProvider

from . import confinement, sandbox, workspace
from .provider import PROVIDER_LABEL

if TYPE_CHECKING:
    from _cli_credentials import ResolvedCredential

__all__ = [
    "HarnessReply",
    "ambient_instruction_paths",
    "build_argv",
    "harness_prompt",
    "launch",
    "run_harness",
    "skill_name_error",
]

#: A slash command name the CLI resolves. Anything else could carry text into
#: the user turn, so it is refused before a process starts.
_SKILL_NAME_RE = re.compile(r"^[a-z0-9][a-z0-9-]{0,63}$")

#: Tools an arm may request. The child holds a model credential and runs with no
#: one to approve a call, so no web or agent tool is offered.
_TOOLS = sandbox.ACTING_TOOLS | {"Read", "Glob", "Grep"}

#: Levels `claude --effort` takes. The CLI only warns on another value, so it is refused here.
EFFORTS = ("low", "medium", "high", "xhigh", "max")

#: The eval cell a harness run bills, for its `transport` record.
PROVIDER = _ClaudeCLIProvider.name

_EMPTY_MCP_CONFIG = '{"mcpServers":{}}'


@dataclass(frozen=True, slots=True)
class HarnessReply:
    """What one harness run returned, plus the facts that show the skill loaded."""

    text: str
    model: str | None
    #: None when the result event carried no usage record, never a zero.
    input_tokens_total: int | None
    output_tokens: int | None
    cli_version: str
    tool_calls: tuple[str, ...]
    invocation: str | None
    credential_step: str | None = None
    #: Calls that returned an error, a refused call included. `tool_calls` names
    #: those calls too, so a lookup count needs both.
    tool_errors: int = 0
    #: None when the run named no reference to look for.
    reference_read: bool | None = None
    file_reads: tuple[_claude_stream.FileRead, ...] = ()


class Launch(NamedTuple):
    """One finished CLI run."""

    stdout: str
    facts: _claude_stream.StreamFacts
    credential: ResolvedCredential
    #: The temp folder of a sandboxed run. It is gone when the run returns.
    temp: str | None


def skill_name_error(name: str) -> str | None:
    """Return why `name` cannot be a slash command, or None when it can."""
    if _SKILL_NAME_RE.fullmatch(name):
        return None
    return f"skill name {name!r} is not a slash command name (lowercase letters, digits, hyphens)"


def harness_prompt(text: str, skill_name: str | None) -> str:
    """Return the user turn: the bare request, or the request behind `/<skill>`."""
    request = text.strip()
    if skill_name is None:
        return request
    error = skill_name_error(skill_name)
    if error is not None:
        raise ValueError(error)
    return f"/{skill_name} {request}"


def _requested_tools(tools: str, reference: str | None = None) -> tuple[str, ...]:
    """Split a comma-separated tool list, and add `Read` for a run with a `reference`.

    Returns:
        The tool names, empty for a tool-free run.

    Raises:
        ValueError: A name is not one of the offered tools.
    """
    names = tuple(tools.split(",")) if tools else ()
    refused = [name for name in names if name not in _TOOLS]
    if refused:
        message = (
            f"harness tools must be a comma-separated subset of "
            f"{sorted(_TOOLS)} with no spaces; got {refused}"
        )
        raise ValueError(message)
    return (
        names
        if reference is None or _claude_stream.READ_TOOL in names
        else (*names, _claude_stream.READ_TOOL)
    )


def _policy(requested: tuple[str, ...], *, fixture: bool) -> confinement.Policy:
    """Pick the confinement that the requested tools need.

    Returns:
        The sandbox for a tool that acts, else the read block or the base settings.
    """
    if sandbox.ACTING_TOOLS.intersection(requested):
        return sandbox.SANDBOXED
    return confinement.policy(confined=bool(requested) or fixture)


def build_argv(
    executable: str,
    model: str,
    tools: str = "",
    *,
    fixture: bool = False,
    effort: str | None = None,
) -> list[str]:
    """Build the shell-free argv. Every arm of one comparison passes the same `tools`.

    Tools or a `fixture` add the read block, and a tool that acts adds the sandbox.
    `run_harness` pairs both with a CLI version check. This function checks no version.
    Without `effort` the CLI picks its own default level.

    Raises:
        ValueError: `effort` is not a level the CLI takes, or a tool is not offered.
    """
    policy = _policy(_requested_tools(tools), fixture=fixture)
    if effort is not None and effort not in EFFORTS:
        message = f"harness effort must be one of {', '.join(EFFORTS)}; got {effort!r}"
        raise ValueError(message)
    return [
        executable,
        "--print",
        "--output-format",
        "stream-json",
        "--verbose",
        "--model",
        model,
        "--setting-sources",
        "project",
        "--settings",
        policy.settings,
        "--strict-mcp-config",
        "--mcp-config",
        _EMPTY_MCP_CONFIG,
        "--tools",
        tools,
        "--no-session-persistence",
        *policy.flags,
        *(("--effort", effort) if effort else ()),
    ]


#: Files the CLI reads from a working directory's ancestors. One of them above
#: the sandbox would load into both arms, so the control would not be empty.
_AMBIENT_NAMES = ("CLAUDE.md", "CLAUDE.local.md", ".claude", ".claude/CLAUDE.md")


def ambient_instruction_paths(start: Path) -> list[Path]:
    """Return instruction files or directories in `start` and its ancestors.

    The user's own `~/.claude` directory is skipped. It is the CLI's user
    config directory, which the transport relocates with `CLAUDE_CONFIG_DIR`,
    and `--setting-sources project` does not read user settings. A temp
    directory under the home directory, as on Windows, would otherwise refuse
    every run. A `CLAUDE.md` inside it is still refused, since an ancestor's
    `.claude/CLAUDE.md` can load as project memory.
    """
    user_config = (Path.home() / ".claude").resolve()
    return [
        folder / name
        for folder in (start.resolve(), *start.resolve().parents)
        for name in _AMBIENT_NAMES
        if (folder / name).exists() and (folder / name).resolve() != user_config
    ]


def launch(
    argv: list[str],
    prompt: str,
    *,
    policy: confinement.Policy,
    fill: Callable[[Path], None],
    timeout: float,
) -> Launch:
    """Run the CLI once in a fresh workspace and profile.

    It raises RuntimeError on a missing credential, a CLI too old for `policy`, a host the
    sandbox was not probed on, and a failed fill or process.

    Returns:
        The raw stream, what it says, and the credential the run used.
    """
    executable = argv[0]
    provider = _ClaudeCLIProvider(executable=executable, timeout=timeout)
    with (
        tempfile.TemporaryDirectory(prefix="eval-claude-harness-") as profile,
        sandbox.private_temp(enabled=policy is sandbox.SANDBOXED) as temp_env,
    ):
        credential = provider._resolve_credential(executable)
        # Allowlisted, not inherited: this child loads the skill under test with
        # slash commands on, so no unrelated parent secret may reach it.
        env = provider._build_env(Path(profile), credential, inherit=False) | temp_env
        if policy is sandbox.SANDBOXED:
            sandbox.refuse_unproven_host(env, Path(profile))
        workspace.require_version(executable, env, policy.minimum)
        stdout = workspace.run_claude(argv, prompt, env=env, timeout=timeout, fill=fill)
    return Launch(stdout, _claude_stream.parse_stream(stdout), credential, temp_env.get("TMPDIR"))


def run_harness(
    text: str,
    *,
    model: str,
    skill_dir: Path | None,
    skill_name: str | None,
    executable: str = "claude",
    timeout: float = 900.0,
    tools: str = "",
    prepare: Callable[[Path], None] | None = None,
    reference: str | None = None,
    effort: str | None = None,
) -> HarnessReply:
    """Run one turn. With `skill_dir`, install that skill and invoke it by name.

    `tools` is a comma-separated subset of `Read`, `Glob`, `Grep`, `Skill`, `Edit`,
    `Write`, and `Bash`. One of the last four turns the sandbox on. `prepare` puts
    fixture files in the workspace, and raises only OSError or RuntimeError;
    `fixture_installer` builds one from a directory.
    `reference` is a path inside the skill. It adds `Read` and fills `reference_read`.
    `effort` is a CLI effort level.

    Raises ValueError on an unknown effort, a tool that is not offered, or a reference
    that the skill lacks or that is not a plain relative path.
    Raises RuntimeError on instruction files above the sandbox, a failed install or
    process, an unsafe prompt, skill, or fixture, a host the sandbox was not probed
    on, a `Read` outside the workspace, an
    incomplete or limit-cut stream, a skill or tool the CLI did not list, an empty
    answer, or a served model outside the requested family.
    """
    requested, fixture = _requested_tools(tools, reference), prepare is not None
    if (skill_dir is None) != (skill_name is None):
        raise ValueError("skill_dir and skill_name are set together or not at all")
    if skill_dir is not None and not (skill_dir / "SKILL.md").is_file():
        raise ValueError(f"skill directory has no SKILL.md: {skill_dir}")
    prompt = harness_prompt(text, skill_name)
    confinement.refuse_unsafe_inputs(prompt, skill_dir, reference)
    ambient = ambient_instruction_paths(Path(tempfile.gettempdir()))
    if ambient:
        raise RuntimeError(
            f"{PROVIDER_LABEL} harness sandbox sits under instruction files "
            f"({', '.join(str(path) for path in ambient)}); set TMPDIR to a directory whose "
            "ancestors hold no CLAUDE.md, CLAUDE.local.md, or .claude directory. "
            "~/.claude itself is allowed, but ~/.claude/CLAUDE.md is not"
        )
    stdout, facts, credential, temp = launch(
        build_argv(executable, model, ",".join(requested), fixture=fixture, effort=effort),
        prompt,
        policy=_policy(requested, fixture=fixture),
        fill=workspace.workspace_filler(prepare, skill_dir, skill_name),
        timeout=timeout,
    )
    if not facts.completed or facts.limit_hit:
        raise RuntimeError(
            f"{PROVIDER_LABEL} harness run did not complete: "
            f"error={facts.failure or facts.limit_hit or 'unknown'}; response redacted"
        )
    if skill_name is not None and skill_name not in facts.skills:
        raise RuntimeError(
            f"{PROVIDER_LABEL} did not list the installed skill {skill_name!r}, "
            "so the turn did not load it"
        )
    if missing := sorted(set(requested) - set(facts.tools_offered)):
        message = f"{PROVIDER_LABEL} did not offer every requested tool: no {', '.join(missing)}"
        raise RuntimeError(message)
    if not facts.final_text.strip():
        raise RuntimeError(f"{PROVIDER_LABEL} harness run returned no answer text")
    if not all(_ClaudeCLIProvider._model_matches(served, model) for served in facts.models):
        raise RuntimeError(
            f"{PROVIDER_LABEL} model attribution mismatch; model identifiers redacted"
        )
    reads = confinement.child_reads(
        stdout, can_read=_claude_stream.READ_TOOL in requested, temp=temp
    )
    served = sorted(facts.models, key=len, reverse=True)
    total = facts.input_tokens + facts.cache_read_tokens + facts.cache_write_tokens
    return HarnessReply(
        text=facts.final_text,
        model=served[0] if served else None,
        input_tokens_total=total if facts.usage_present else None,
        output_tokens=facts.output_tokens if facts.usage_present else None,
        cli_version=facts.cli_version,
        tool_calls=facts.tool_calls,
        invocation=None if skill_name is None else f"/{skill_name}",
        credential_step=credential.step,
        tool_errors=facts.tool_errors,
        reference_read=confinement.opened_reference(reads, skill_name, reference),
        file_reads=reads,
    )
