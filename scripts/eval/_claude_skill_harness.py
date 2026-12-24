"""Claude Code CLI run with one project skill installed, for the skill-routed arm.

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
expansion before loading the project skill.

By default `--tools ""` leaves the model no tool to call. An instruction that
works only when the model reads files, such as a docs index in CLAUDE.md, needs
`tools` and `prepare` (issue #7877): `tools` names read-only tools, and `prepare`
puts fixture files in the workspace. Measured 2026-12-24 on claude 2.1.357:
- The CLI refused `Read`, `Glob`, and `Grep` on a path outside the workspace.
- A skill that declares `allowed-tools: Read` lifted that refusal and read a file
  outside it. So a run with `tools` fails here when a Markdown file under a
  `.claude` directory grants tools, or when the workspace holds a symlink.
- It dropped an unknown tool name without an error, so a run fails here when
  `system/init` does not list every requested tool.
"""

from __future__ import annotations

import json
import re
import shutil
import tempfile
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

import yaml
from _claude_cli import PROVIDER_LABEL, _ClaudeCLIProvider
from _claude_stream import parse_stream
from _cli_transport import run_cli, validate_timeout

__all__ = [
    "HarnessReply",
    "ambient_instruction_paths",
    "build_argv",
    "fixture_installer",
    "harness_prompt",
    "run_harness",
    "skill_name_error",
]

#: A slash command name the CLI resolves. Anything else could carry text into
#: the user turn, so it is refused before a process starts.
_SKILL_NAME_RE = re.compile(r"^[a-z0-9][a-z0-9-]{0,63}$")

#: Tools an arm may request. The child holds a model credential and runs with no
#: one to approve a call, so no shell, write, or network tool is offered.
_READ_ONLY_TOOLS = frozenset({"Read", "Glob", "Grep"})

_EMPTY_MCP_CONFIG = '{"mcpServers":{}}'
_READ_ONLY_SETTINGS = '{"disableAllHooks":true,"disableSkillShellExecution":true}'
# Claude Code 2.1.91 added disableSkillShellExecution.
_MIN_SAFE_VERSION = (2, 1, 91)
_VERSION_RE = re.compile(r"^([0-9]+)\.([0-9]+)\.([0-9]+) \(Claude Code\)$")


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


def _requested_tools(tools: str) -> tuple[str, ...]:
    """Split a comma-separated tool list, refusing any tool that is not read-only."""
    names = tuple(tools.split(",")) if tools else ()
    refused = [name for name in names if name not in _READ_ONLY_TOOLS]
    if refused:
        raise ValueError(
            f"harness tools must be a comma-separated subset of "
            f"{sorted(_READ_ONLY_TOOLS)} with no spaces; got {refused}"
        )
    return names


def build_argv(executable: str, model: str, tools: str = "") -> list[str]:
    """Build the shell-free argv. Every arm of one comparison passes the same `tools`."""
    _requested_tools(tools)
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
        _READ_ONLY_SETTINGS,
        "--strict-mcp-config",
        "--mcp-config",
        _EMPTY_MCP_CONFIG,
        "--tools",
        tools,
        "--no-session-persistence",
    ]


def _require_safe_skill_settings(executable: str, env: dict[str, str]) -> None:
    output = run_cli(
        [executable, "--version"], None, provider_label=PROVIDER_LABEL, env=env, timeout=10
    )
    first_line, _, _ = output.stdout.strip().partition("\n")
    match = _VERSION_RE.fullmatch(first_line)
    if match is None or tuple(map(int, match.groups())) < _MIN_SAFE_VERSION:
        message = "The rule-activation harness requires Claude Code 2.1.91 or later."
        raise RuntimeError(message)


def _installer(skill_dir: Path, skill_name: str) -> Callable[[Path], None]:
    """Return a `run_cli` prepare hook that copies the skill into the workspace.

    A copy failure (a dangling link, an unreadable file) is raised as
    RuntimeError, so the runner records the cell as errored instead of dying.
    """
    source = skill_dir.resolve()

    def _install(workspace: Path) -> None:
        target = workspace / ".claude" / "skills" / skill_name
        try:
            shutil.copytree(source, target, ignore=shutil.ignore_patterns("__pycache__"))
        except (OSError, shutil.Error) as exc:
            raise RuntimeError(
                f"{PROVIDER_LABEL} harness could not install skill {skill_name!r}: "
                f"{type(exc).__name__}"
            ) from None

    return _install


def _first_symlink(root: Path) -> Path | None:
    """Return a symlink under `root`, or None. `rglob` does not follow the links it finds."""
    return next((path for path in sorted(root.rglob("*")) if path.is_symlink()), None)


def fixture_installer(fixture_dir: Path) -> Callable[[Path], None]:
    """Return a `prepare` hook that copies a fixture directory's contents into the workspace.

    A symlink is refused: the copy would turn its target into a workspace file,
    so a file from outside the fixture would become readable.
    """
    source = fixture_dir.resolve()
    if not source.is_dir():
        raise ValueError(f"fixture directory does not exist: {fixture_dir}")
    link = _first_symlink(source)
    if link is not None:
        raise ValueError(f"fixture directory holds a symlink: {link}")

    def _install(workspace: Path) -> None:
        shutil.copytree(source, workspace, dirs_exist_ok=True)

    return _install


#: Project settings load in the child, so a fixture that carries one could grant
#: permissions or redirect the endpoint the credential is sent to.
_PROJECT_SETTINGS = (".claude/settings.json", ".claude/settings.local.json")


def _grants_tools(markdown: Path) -> bool:
    """Return whether the frontmatter declares `allowed-tools`. Invalid YAML counts as a grant."""
    lines = markdown.read_text(encoding="utf-8", errors="replace").lstrip("\ufeff").splitlines()
    if not lines or lines[0].strip() != "---":
        return False
    end = next((i for i, line in enumerate(lines[1:], 1) if line.strip() == "---"), len(lines))
    try:
        front = yaml.safe_load("\n".join(lines[1:end]))
    except yaml.YAMLError:
        return True
    return isinstance(front, dict) and any(
        str(key).lower().replace("_", "-") == "allowed-tools" for key in front
    )


def _require_confined_workspace(workspace: Path) -> None:
    """Refuse a workspace that would let a read-only tool reach a file outside it."""
    link = _first_symlink(workspace)
    if link is not None:
        raise RuntimeError(
            f"{PROVIDER_LABEL} harness workspace holds a symlink: {link.relative_to(workspace)}"
        )
    for path in sorted(workspace.rglob("*.md")):
        relative = path.relative_to(workspace)
        if ".claude" in relative.parts and _grants_tools(path):
            raise RuntimeError(
                f"{PROVIDER_LABEL} harness runs with tools, and {relative} declares "
                "allowed-tools, which lets the child read outside the workspace"
            )


def _workspace_preparer(
    prepare: Callable[[Path], None] | None,
    skill_dir: Path | None,
    skill_name: str | None,
    confine: bool,
) -> Callable[[Path], None]:
    """Return one `run_cli` prepare hook: fixture files first, then the skill.

    A filesystem failure in `prepare` is raised as RuntimeError, like a skill
    copy failure. `confine` adds the checks that a run with tools needs.
    """

    def _prepare(workspace: Path) -> None:
        if prepare is not None:
            try:
                prepare(workspace)
            except (OSError, shutil.Error) as exc:
                raise RuntimeError(
                    f"{PROVIDER_LABEL} harness could not prepare the workspace: "
                    f"{type(exc).__name__}"
                ) from None
        planted = [name for name in _PROJECT_SETTINGS if (workspace / name).exists()]
        if planted:
            raise RuntimeError(
                f"{PROVIDER_LABEL} harness fixture carries project settings "
                f"({', '.join(planted)}), which the child would load"
            )
        if skill_dir is not None and skill_name is not None:
            link = _first_symlink(skill_dir.resolve()) if confine else None
            if link is not None:
                raise RuntimeError(f"{PROVIDER_LABEL} harness skill holds a symlink: {link}")
            _installer(skill_dir, skill_name)(workspace)
        if confine:
            _require_confined_workspace(workspace)

    return _prepare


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


def _stream_extras(stdout: str) -> tuple[list[str] | None, list[str], bool]:
    """Return the skills and tools `system/init` listed, and whether `result` carried usage.

    `parse_stream` reads none of them. None for the skills means no init event.
    """
    skills: list[str] | None = None
    tools: list[str] = []
    usage_present = False
    for line in stdout.splitlines():
        try:
            event = json.loads(line)
        except json.JSONDecodeError:
            continue
        if not isinstance(event, dict):
            continue
        if event.get("type") == "system" and event.get("subtype") == "init":
            listed = event.get("skills")
            skills = [str(name) for name in listed] if isinstance(listed, list) else []
            offered = event.get("tools")
            tools = [str(name) for name in offered] if isinstance(offered, list) else []
        elif event.get("type") == "result":
            usage_present = isinstance(event.get("usage"), dict)
    return skills, tools, usage_present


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
) -> HarnessReply:
    """Run one turn. With `skill_dir`, install that skill and invoke it by name.

    `tools` is a comma-separated subset of the read-only tools; the default
    offers none. `prepare` is handed the workspace before the CLI starts, to put
    fixture files there; `fixture_installer` builds one from a directory. The
    reply's `tool_calls` names each call the model made, and `tool_errors` counts
    the calls that failed or were refused.

    Raises ValueError on a tool that is not read-only. Raises RuntimeError on
    instruction files above the sandbox, a failed install or process, a fixture
    with project settings, a tool grant or symlink in a run with tools, an
    incomplete or limit-cut stream, a skill or tool the CLI did not list, an
    empty answer, or a served model outside the requested family.
    """
    requested = _requested_tools(tools)
    if (skill_dir is None) != (skill_name is None):
        raise ValueError("skill_dir and skill_name are set together or not at all")
    if skill_dir is not None and not (skill_dir / "SKILL.md").is_file():
        raise ValueError(f"skill directory has no SKILL.md: {skill_dir}")
    prompt = harness_prompt(text, skill_name)
    ambient = ambient_instruction_paths(Path(tempfile.gettempdir()))
    if ambient:
        raise RuntimeError(
            f"{PROVIDER_LABEL} harness sandbox sits under instruction files "
            f"({', '.join(str(path) for path in ambient)}); set TMPDIR to a directory whose "
            "ancestors hold no CLAUDE.md, CLAUDE.local.md, or .claude directory. "
            "~/.claude itself is allowed, but ~/.claude/CLAUDE.md is not"
        )
    seconds = validate_timeout(timeout)
    provider = _ClaudeCLIProvider(executable=executable, timeout=seconds)
    with tempfile.TemporaryDirectory(prefix="eval-claude-harness-") as profile:
        credential = provider._resolve_credential(executable)
        # Allowlisted, not inherited: this child loads the skill under test with
        # slash commands on, so no unrelated parent secret may reach it.
        env = provider._build_env(Path(profile), credential, inherit=False)
        _require_safe_skill_settings(executable, env)
        completed = run_cli(
            build_argv(executable, model, tools),
            prompt,
            provider_label=PROVIDER_LABEL,
            env=env,
            timeout=seconds,
            prepare=_workspace_preparer(prepare, skill_dir, skill_name, bool(requested)),
        )
    facts = parse_stream(completed.stdout)
    if not facts.completed or facts.limit_hit:
        raise RuntimeError(
            f"{PROVIDER_LABEL} harness run did not complete: "
            f"error={facts.failure or facts.limit_hit or 'unknown'}; response redacted"
        )
    skills, offered, usage_present = _stream_extras(completed.stdout)
    if skill_name is not None and (skills is None or skill_name not in skills):
        raise RuntimeError(
            f"{PROVIDER_LABEL} did not list the installed skill {skill_name!r}, "
            "so the turn did not load it"
        )
    missing = [name for name in requested if name not in offered]
    if missing:
        raise RuntimeError(f"{PROVIDER_LABEL} did not offer the requested tools {missing}")
    if not facts.final_text.strip():
        raise RuntimeError(f"{PROVIDER_LABEL} harness run returned no answer text")
    if not all(_ClaudeCLIProvider._model_matches(served, model) for served in facts.models):
        raise RuntimeError(
            f"{PROVIDER_LABEL} model attribution mismatch; model identifiers redacted"
        )
    served = sorted(facts.models, key=len, reverse=True)
    total = facts.input_tokens + facts.cache_read_tokens + facts.cache_write_tokens
    return HarnessReply(
        text=facts.final_text,
        model=served[0] if served else None,
        input_tokens_total=total if usage_present else None,
        output_tokens=facts.output_tokens if usage_present else None,
        cli_version=facts.cli_version,
        tool_calls=facts.tool_calls,
        invocation=None if skill_name is None else f"/{skill_name}",
        credential_step=credential.step,
        tool_errors=facts.tool_errors,
    )
