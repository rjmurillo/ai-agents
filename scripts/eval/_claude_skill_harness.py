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
not reach it. Only project settings load, and the workspace holds nothing but the copied skill.
`--tools ""` leaves the model no tool to call. The CLI also disables native
hooks and skill shell expansion before loading the project skill. Every arm
refuses a prompt or skill whose `@` mention names a file outside the workspace,
because the CLI expands one without a tool call.

With `reference`, for the skill-read arm (issue #7927), the only tool is
`Read`, so the model can open the skill's own reference files. The reply then
records every `Read` and whether one returned that reference. A run that never
opens it is a result, not an error. A skill whose frontmatter holds anything but
inert keys is refused. The CLI denies
a `Read` outside the workspace; a run that got such text anyway raises, so its
response is never judged or saved.
"""

from __future__ import annotations

import json
import re
import shutil
import tempfile
from collections.abc import Callable
from dataclasses import dataclass
from itertools import takewhile
from pathlib import Path

import _claude_stream
from _claude_cli import PROVIDER_LABEL, _ClaudeCLIProvider
from _cli_transport import run_cli, validate_timeout

__all__ = [
    "HarnessReply",
    "ambient_instruction_paths",
    "build_argv",
    "frontmatter_error",
    "harness_prompt",
    "refuse_outside_mentions",
    "run_harness",
    "skill_name_error",
]

#: A slash command name the CLI resolves. Anything else could carry text into
#: the user turn, so it is refused before a process starts.
_SKILL_NAME_RE = re.compile(r"^[a-z0-9][a-z0-9-]{0,63}$")

#: A frontmatter line a skill-read target may start with. Any other key, such as
#: `allowed-tools` or `hooks`, could widen what the child may do.
_INERT_FIELD_RE = re.compile(
    r"(?:name|version|description|license|metadata|argument-hint|user-invocable):(?:\s|$)"
)
#: Names a skill may not hold, because the CLI would load them as instructions.
#: Lowercase, since a case-insensitive disk loads `claude.md` too.
_INSTRUCTION_NAMES = frozenset({"claude.md", "claude.local.md", "agents.md", ".claude"})
#: One `@` file mention, read both as a bare word and as a quoted path. Only a
#: character measured to stop the expansion may stand before a skipped `@`.
_MENTION_RE = re.compile(r"""(?<![A-Za-z"`\[(^,>:])@(?=(\S*))(?=(?:"([^"]*)|'([^'\n]*))?)""")
#: What the CLI trims from a mention: quotes, any whitespace, a byte order mark.
_MENTION_EDGE_RE = re.compile(r"""^[\s\ufeff"']+|[\s\ufeff"']+$""")
#: A value the CLI fills into a skill body. PowerShell's `$env:` is not one.
_PLACEHOLDER_RE = re.compile(r"\$(?!env:)(?:\w+|\{[^}\n]*\})(?:\[\d+\])?")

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
    #: None when the run named no reference to look for.
    reference_read: bool | None = None
    file_reads: tuple[_claude_stream.FileRead, ...] = ()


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


def build_argv(executable: str, model: str, tools: str = "") -> list[str]:
    """Build the shell-free argv. `tools` is empty except on the skill-read arm."""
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
        refuse_unsafe_files(source, skill_name)
        try:
            shutil.copytree(source, target, ignore=shutil.ignore_patterns("__pycache__"))
        except (OSError, shutil.Error) as exc:
            raise RuntimeError(
                f"{PROVIDER_LABEL} harness could not install skill {skill_name!r}: "
                f"{type(exc).__name__}"
            ) from None

    return _install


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


def _stream_extras(stdout: str) -> tuple[list[str] | None, bool]:
    """Return the skills `system/init` listed, and whether `result` carried usage.

    `parse_stream` reads neither. None for the skills means no init event.
    """
    skills: list[str] | None = None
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
        elif event.get("type") == "result":
            usage_present = isinstance(event.get("usage"), dict)
    return skills, usage_present


def child_reads(stdout: str, reference: str | None) -> tuple[_claude_stream.FileRead, ...]:
    """List what a skill-read run opened. Other arms have no `Read`, so nothing.

    Returns:
        The reads in stream order.

    Raises:
        RuntimeError: Text came back from outside the workspace.
    """
    reads = _claude_stream.file_reads(stdout) if reference else ()
    if any(read.returned and read.path is None for read in reads):
        message = (
            f"{PROVIDER_LABEL} harness run read a file outside its workspace; response redacted"
        )
        raise RuntimeError(message)
    return reads


def opened_reference(
    reads: tuple[_claude_stream.FileRead, ...], skill_name: str | None, reference: str | None
) -> bool | None:
    """Tell whether text of the skill's reference came back.

    A `Read` of a line range counts, so this shows an opened file, not a full one.

    Returns:
        None when the run named no reference to look for.
    """
    wanted = _claude_stream.FileRead(f".claude/skills/{skill_name}/{reference}", returned=True)
    return wanted in reads if reference else None


def frontmatter_error(skill_dir: Path) -> str | None:
    """Check that the skill's frontmatter holds inert keys only.

    Reads lines, not YAML, so the runner needs no extra package. Every line must
    be blank, indented, a comment, or start with an inert key, which leaves no
    place for another top-level key. The first line must start with a key, so an
    indented mapping cannot hide one.

    Returns:
        Why the skill-read arm refuses the skill, or None when it does not.
    """
    lines = (skill_dir / "SKILL.md").read_text(encoding="utf-8").split("\n")
    block = [*takewhile(lambda line: line.removesuffix("\r") != "---", lines[1:])]
    # splitlines also breaks on the separators that only a YAML parser honors.
    fields = "\n".join(block).splitlines()
    closed = lines[0].removesuffix("\r") == "---" and len(block) < len(lines) - 1
    started = bool(fields) and _INERT_FIELD_RE.match(fields[0])
    inert = all(
        not line.strip() or line[0] in " \t#" or _INERT_FIELD_RE.match(line) for line in fields
    )
    if closed and started and inert:
        return None
    return (
        f"skill {skill_dir.name} has frontmatter the skill-read arm does not allow; only name, "
        "version, description, license, metadata, argument-hint and user-invocable may appear"
    )


def _mentions_outside_file(text: str) -> bool:
    """Find an `@` mention of a home, absolute, or parent-relative path.

    Measured 2026-12-24 on claude 2.1.357, 8 of 8 runs: the CLI expands a mention
    at the start of a line or after a space, code fences and longer backtick spans
    included. It does not expand one after a letter, a backtick, or any of these:
    `"`, `[`, `(`, `^`, `,`, `>`, `:`. Every other character counts as unmeasured.
    In 4 of 4 more runs it trimmed a double-quoted path and read it across lines.

    Returns:
        Whether the text holds one.
    """
    paths = [
        _MENTION_EDGE_RE.sub("", part) for match in _MENTION_RE.findall(text) for part in match
    ]
    return any(
        path.startswith(("~", "/", "\\"))
        or re.match(r"[A-Za-z]:[\\/]", path)
        or ".." in re.split(r"[\\/]", path)
        for path in paths
    )


def refuse_outside_mentions(prompt: str, skill_dir: Path | None) -> None:
    """Refuse a prompt or skill whose `@` mention names a file outside the workspace.

    `--print` expands a mention in the prompt and in a skill body from anywhere on
    the host, even with `--tools ""`. No tool event records it, so the check runs
    before launch. A mention inside a file that `Read` returned was not expanded in
    3 of 3 runs, so reference files are not scanned. A placeholder counts as an
    outside path, because the CLI fills it before it expands mentions. For the same
    reason a skill with a placeholder refuses any prompt that holds an `@`:
    shell-style splitting can strip the quote that kept it from expanding.

    Raises:
        RuntimeError: The prompt or the skill holds such a mention.
    """
    texts = [prompt]
    filled = False
    if skill_dir is not None:
        body = (skill_dir / "SKILL.md").read_text(encoding="utf-8", errors="replace")
        rendered, count = _PLACEHOLDER_RE.subn("/../ ", body)
        texts.append(rendered)
        filled = count > 0 and "@" in prompt
    if filled or any(map(_mentions_outside_file, texts)):
        message = (
            f"{PROVIDER_LABEL} harness refused a prompt or skill that mentions a file outside "
            "the workspace, or a prompt with an `@` for a skill that fills in arguments"
        )
        raise RuntimeError(message)


def refuse_unsafe_inputs(prompt: str, skill_dir: Path | None, reference: str | None) -> None:
    """Run every check that reads the prompt or the skill, before a process starts.

    Raises:
        ValueError: The skill has no such reference.
        RuntimeError: The skill or prompt could reach outside the workspace.
    """
    if reference is not None:
        if skill_dir is None or not (skill_dir / reference).is_file():
            message = f"skill directory has no reference: {reference}"
            raise ValueError(message)
        error = frontmatter_error(skill_dir)
        if error:
            raise RuntimeError(error)
    refuse_outside_mentions(prompt, skill_dir)


def refuse_unsafe_files(source: Path, skill_name: str) -> None:
    """Refuse a skill directory that would bring other files into the workspace.

    Raises:
        RuntimeError: A link leaves the skill, or it holds an instruction file.
    """
    for path in source.rglob("*"):
        if not path.resolve().is_relative_to(source):
            # copytree follows links, so this one would copy a host file in.
            reason = "a link leaves it"
        elif path.name.casefold() in _INSTRUCTION_NAMES:
            # `Read` loads one of these from a folder it opens, with its `@` imports.
            reason = "it holds an instruction file"
        else:
            continue
        message = f"{PROVIDER_LABEL} harness refused skill {skill_name!r}: {reason}"
        raise RuntimeError(message)


def run_harness(
    text: str,
    *,
    model: str,
    skill_dir: Path | None,
    skill_name: str | None,
    executable: str = "claude",
    timeout: float = 900.0,
    reference: str | None = None,
) -> HarnessReply:
    """Run one turn. With `skill_dir`, install that skill and invoke it by name.

    `reference` is a path inside the skill directory. It grants the `Read` tool
    and fills `reference_read` on the reply.

    Raises RuntimeError on instruction files above the sandbox, a failed
    install or process, an incomplete or limit-cut stream, a skill the CLI did
    not list, an empty answer, or a served model outside the requested family.
    """
    if (skill_dir is None) != (skill_name is None):
        raise ValueError("skill_dir and skill_name are set together or not at all")
    if skill_dir is not None and not (skill_dir / "SKILL.md").is_file():
        raise ValueError(f"skill directory has no SKILL.md: {skill_dir}")
    prompt = harness_prompt(text, skill_name)
    refuse_unsafe_inputs(prompt, skill_dir, reference)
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
    prepare = None if skill_dir is None or skill_name is None else _installer(skill_dir, skill_name)
    with tempfile.TemporaryDirectory(prefix="eval-claude-harness-") as profile:
        credential = provider._resolve_credential(executable)
        # Allowlisted, not inherited: this child loads the skill under test with
        # slash commands on, so no unrelated parent secret may reach it.
        env = provider._build_env(Path(profile), credential, inherit=False)
        _require_safe_skill_settings(executable, env)
        completed = run_cli(
            build_argv(executable, model, _claude_stream.READ_TOOL if reference else ""),
            prompt,
            provider_label=PROVIDER_LABEL,
            env=env,
            timeout=seconds,
            prepare=prepare,
        )
    facts = _claude_stream.parse_stream(completed.stdout)
    if not facts.completed or facts.limit_hit:
        raise RuntimeError(
            f"{PROVIDER_LABEL} harness run did not complete: "
            f"error={facts.failure or facts.limit_hit or 'unknown'}; response redacted"
        )
    skills, usage_present = _stream_extras(completed.stdout)
    if skill_name is not None and (skills is None or skill_name not in skills):
        raise RuntimeError(
            f"{PROVIDER_LABEL} did not list the installed skill {skill_name!r}, "
            "so the turn did not load it"
        )
    if not facts.final_text.strip():
        raise RuntimeError(f"{PROVIDER_LABEL} harness run returned no answer text")
    if not all(_ClaudeCLIProvider._model_matches(served, model) for served in facts.models):
        raise RuntimeError(
            f"{PROVIDER_LABEL} model attribution mismatch; model identifiers redacted"
        )
    reads = child_reads(completed.stdout, reference)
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
        reference_read=opened_reference(reads, skill_name, reference),
        file_reads=reads,
    )
