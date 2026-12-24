"""What a harness child may open, and what it opened (issue #7927).

`_claude_skill_harness` runs a skill in a workspace that holds nothing else.
The checks here refuse, before launch, an input that would carry in a file from
outside that workspace. After a skill-read run, `child_reads` returns every file
the model opened, and raises when one came from outside.
"""

from __future__ import annotations

import json
import re
from itertools import takewhile
from pathlib import Path
from typing import Any, NamedTuple

from _claude_cli import PROVIDER_LABEL

__all__ = [
    "READ_TOOL",
    "FileRead",
    "child_reads",
    "file_reads",
    "frontmatter_error",
    "opened_reference",
    "refuse_outside_mentions",
    "refuse_unsafe_files",
    "refuse_unsafe_inputs",
]

JsonObject = dict[str, Any]

#: The one tool the skill-read arm grants.
READ_TOOL = "Read"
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
_MENTION_RE = re.compile(r"""(?<![A-Za-z0-9_"`\[(^,>:])@(?=(\S*))(?=(?:"([^"]*)|'([^'\n]*))?)""")
#: What the CLI trims from a mention: quotes, any whitespace, a byte order mark.
_MENTION_EDGE_RE = re.compile(r"""^[\s\ufeff"']+|[\s\ufeff"']+$""")
#: A value the CLI fills into a skill body. PowerShell's `$env:` is not one.
_PLACEHOLDER_RE = re.compile(r"\$(?!env:)(?:\w+|\{[^}\n]*\})(?:\[\d+\])?")


class FileRead(NamedTuple):
    """One `Read` call: its workspace-relative path, and whether the text came back."""

    #: None when the path is outside the workspace.
    path: str | None
    returned: bool


def _events(stdout: str) -> list[JsonObject]:
    """Parse the stream, without the lines that are not JSON objects.

    Returns:
        The events in order.
    """
    events: list[JsonObject] = []
    for line in stdout.splitlines():
        try:
            event = json.loads(line)
        except json.JSONDecodeError:
            continue
        if isinstance(event, dict):
            events.append(event)
    return events


def _content_blocks(events: list[JsonObject]) -> list[JsonObject]:
    """Collect the content blocks of every message.

    Returns:
        The blocks in stream order.
    """
    messages = [event.get("message") for event in events]
    contents = [message.get("content") for message in messages if isinstance(message, dict)]
    return [
        block
        for content in contents
        if isinstance(content, list)
        for block in content
        if isinstance(block, dict)
    ]


def _workspace(events: list[JsonObject]) -> Path | None:
    """Find the working directory `system/init` reported.

    Returns:
        The resolved directory, or None when no init event names one.
    """
    folders = [event.get("cwd") for event in events if event.get("subtype") == "init"]
    return next((Path(folder).resolve() for folder in folders if isinstance(folder, str)), None)


def _inside(workspace: Path | None, path: str | None) -> str | None:
    """Place a path the model named.

    Returns:
        The path relative to the workspace, or None when it is outside.
    """
    if workspace is None or not isinstance(path, str) or path.startswith("~"):
        return None
    target = (workspace / path).resolve()
    return target.relative_to(workspace).as_posix() if target.is_relative_to(workspace) else None


def file_reads(stdout: str) -> tuple[FileRead, ...]:
    """List every `Read` call in the stream, with whether its text came back.

    The call alone is not proof: a denied or missing read also leaves a
    `tool_use` block. Only a matching `tool_result` with no error shows the text
    arrived. A path outside the workspace is recorded as None, so this record
    names no host path. The response text is not filtered.

    Returns:
        The reads in stream order.
    """
    events = _events(stdout)
    workspace = _workspace(events)
    blocks = _content_blocks(events)
    returned = {
        block.get("tool_use_id")
        for block in blocks
        if block.get("type") == "tool_result" and not block.get("is_error")
    }
    reads: list[FileRead] = []
    for block in blocks:
        if block.get("type") == "tool_use" and block.get("name") == READ_TOOL:
            call = block.get("input")
            path = call.get("file_path") if isinstance(call, dict) else None
            reads.append(FileRead(_inside(workspace, path), returned=block.get("id") in returned))
    return tuple(reads)


def child_reads(stdout: str, reference: str | None) -> tuple[FileRead, ...]:
    """List what a skill-read run opened. Other arms have no `Read`, so nothing.

    Returns:
        The reads in stream order.

    Raises:
        RuntimeError: Text came back from outside the workspace.
    """
    reads = file_reads(stdout) if reference else ()
    if any(read.returned and read.path is None for read in reads):
        message = (
            f"{PROVIDER_LABEL} harness run read a file outside its workspace; response redacted"
        )
        raise RuntimeError(message)
    return reads


def opened_reference(
    reads: tuple[FileRead, ...], skill_name: str | None, reference: str | None
) -> bool | None:
    """Tell whether the text of the skill's reference came back.

    Returns:
        None when the run named no reference to look for.
    """
    wanted = FileRead(f".claude/skills/{skill_name}/{reference}", returned=True)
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

    Measured 2026-12-24 on claude 2.1.357, 4 of 4 runs: the CLI expands a mention
    at the start of a line or after a space, code fences and longer backtick spans
    included. It does not expand one after a letter, quote, bracket, or backtick.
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
            f"{PROVIDER_LABEL} harness refused a prompt or skill that mentions a file "
            "outside the workspace"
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
