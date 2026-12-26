"""What a harness child may open: checks before the launch, and on the reads it made."""

from __future__ import annotations

import re
from itertools import takewhile
from pathlib import PurePosixPath
from typing import TYPE_CHECKING, NamedTuple

import _claude_stream

from .provider import PROVIDER_LABEL

if TYPE_CHECKING:
    from pathlib import Path

__all__ = [
    "child_reads",
    "frontmatter_error",
    "opened_reference",
    "policy",
    "refuse_outside_mentions",
    "refuse_unsafe_files",
    "refuse_unsafe_inputs",
    "run_folder",
    "tool_inputs",
    "tool_output",
]


class Policy(NamedTuple):
    """The CLI settings of a run, the first CLI version that honors them all, and extra flags."""

    settings: str
    minimum: tuple[int, int, int]
    flags: tuple[str, ...] = ()


# Claude Code 2.1.91 added disableSkillShellExecution.
_BASE = Policy('{"disableAllHooks":true,"disableSkillShellExecution":true}', (2, 1, 91))
#: The same, plus a read block that beats a grant in a skill or agent. 2.1.257
#: added it, and an older CLI ignores the key.
_CONFINED = Policy(
    _BASE.settings.removesuffix("}")
    + ',"permissions":{"blockReadsOutsideWorkingDirectories":true}}',
    (2, 1, 257),
)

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


def policy(*, confined: bool) -> Policy:
    """Pick the policy of a run that cannot act. Tools or fixture files need the read block.

    Returns:
        The settings and version floor, which belong together.
    """
    return _CONFINED if confined else _BASE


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
        ValueError: The skill has no such reference, or it is not a plain relative path.
        RuntimeError: The skill or prompt could reach outside the workspace.
    """
    if reference is not None:
        # `opened_reference` compares this text with a path relative to the workspace.
        path = PurePosixPath(reference)
        plain = path.as_posix() == reference and not path.is_absolute() and ".." not in path.parts
        if skill_dir is None or not plain or not (skill_dir / reference).is_file():
            message = f"skill directory has no reference at a plain relative path: {reference}"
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


#: Shared with the probe.
run_folder = _claude_stream.run_folder
tool_inputs = _claude_stream.tool_inputs
tool_output = _claude_stream.tool_output


def child_reads(
    stdout: str, *, can_read: bool, temp: str | None = None
) -> tuple[_claude_stream.FileRead, ...]:
    """List what a run with the `Read` tool opened. Other runs have none, so nothing.

    A `Grep` or `Glob` outside the workspace is not checked here. The read block
    in the CLI settings is the only guard for those two. `temp` is the run's own temp
    folder, where the CLI keeps the output of a background command. Both folders are gone
    by now, so a link the child made in one is not followed here. The CLI refuses such a
    read, and the probe checks that it does.

    Returns:
        The reads in stream order.

    Raises:
        RuntimeError: Text came back from outside the workspace and `temp`.
    """
    reads = _claude_stream.file_reads(stdout, temp) if can_read else ()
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
    The path is compared as the model named it. A read through a fixture link does
    not count, but `file_reads` lists it.

    Returns:
        None when the run named no reference to look for.
    """
    wanted = _claude_stream.FileRead(f".claude/skills/{skill_name}/{reference}", returned=True)
    return wanted in reads if reference else None
