"""Rule 6 of ``check_correction_cases.py``: a draft case is safe to run (issue #8207)."""

from __future__ import annotations

import re
from typing import TYPE_CHECKING, cast

from scripts.eval.skill_cases import frontmatter_lines, parse_frontmatter

if TYPE_CHECKING:
    from pathlib import Path

    from scripts.validation.correction_case_types import JsonObject

# The grader fields that ``digest`` holds. The gate refuses a grader with any other field,
# because an edit to it would not show in the digest.
GRADER_TYPES = ("regex", "llm")
GRADER_FIELDS = ("arm", "target", "pattern", "flags", "match")
GRADER_MATCHES = ("contains", "not_contains")
# An agent drafts a case from text that an outside person can have written, and the case runs
# before a person reviews it. So it lists no tool that writes, runs a command, or uses the network.
CASE_TOOLS = frozenset({"Skill", "Read", "Glob", "Grep"})
_SETTINGS = ("max_turns", "allowed_tools", "artifact_publish")
PROMPT_KEYS = frozenset(("name", "description", "expected_outcome", "tags", *_SETTINGS))
# The host runs each prompt.md at any depth as a case, so no grader can have that name.
FROZEN_FILE = r"prompt\.md|controls\.json|graders/(?!(?i:prompt\.md))[^/]+\.md"
CASE_FILE = re.compile(rf"{FROZEN_FILE}|provenance\.json|graders")
# A case name, and the key of a correction.
NAME_RE = re.compile(r"[a-z0-9]+(?:-[a-z0-9]+)*")


def _front(path: Path) -> tuple[JsonObject, bool]:
    text = path.read_bytes().decode("utf-8")
    # The host can end a line where this reader does not, and find another key there.
    if text.splitlines() != text.removesuffix("\n").split("\n"):
        message = f"{path.name} holds a line break other than LF"
        raise ValueError(message)
    keys = [line.partition(": ")[0] for line in frontmatter_lines(text, str(path))[0]]
    # The reader keeps the last copy of a key. The host can keep another one.
    meta = cast("JsonObject", parse_frontmatter(text, str(path))[0])
    return meta, len(keys) != len(set(keys))


def outside_digest(case_dir: Path) -> list[str]:
    """Check that the digest of a case holds each grader field.

    Returns:
        The problems found.
    """
    problems = []
    for path in sorted((case_dir / "graders").glob("*.md")):
        meta, repeats = _front(path)
        extra = sorted(set(meta) - {"type", *GRADER_FIELDS})
        if meta.get("type") not in GRADER_TYPES or extra or repeats:
            problems.append(
                f"{path.name}: the digest covers only the types {', '.join(GRADER_TYPES)}"
                f" and the fields {', '.join(GRADER_FIELDS)}, each one time; found type"
                f" {meta.get('type')}, extra fields {extra}"
            )
        # The digest reads an empty value as an absent one, but the grader would not.
        if meta.get("match", "contains") not in GRADER_MATCHES:
            problems.append(f"{path.name}: match must be contains or not_contains")
    return problems


def file_problems(case_dir: Path) -> list[str]:
    """Check the name of a case and the list of its files.

    Returns:
        The problems found.
    """
    names = [path.relative_to(case_dir).as_posix() for path in sorted(case_dir.rglob("*"))]
    # The freeze and the digest read only these files, so another one could change unseen.
    problems = [f"{name}: not a file of a case" for name in names if not CASE_FILE.fullmatch(name)]
    # git stores a link as its target path, so the freeze would read that path as the file.
    if any(path.is_symlink() for path in (case_dir, *case_dir.rglob("*"))):
        problems.append("holds a symlink; commit the file itself")
    if not NAME_RE.fullmatch(case_dir.name):
        problems.append("the name must be kebab-case")
    return problems


def prompt_problems(case_dir: Path) -> list[str]:
    """Check the settings that a prompt asks the host for.

    Returns:
        The problems found.
    """
    meta, repeats = _front(case_dir / "prompt.md")
    problems = []
    if repeats or not set(meta) <= PROMPT_KEYS:
        problems.append(
            f"prompt.md must hold each key one time, and only {', '.join(sorted(PROMPT_KEYS))}"
        )
    tools = meta.get("allowed_tools")
    # The host reads an empty list as its default tools.
    if not isinstance(tools, list) or not tools or not set(tools) <= CASE_TOOLS:
        problems.append(f"allowed_tools must list only {', '.join(sorted(CASE_TOOLS))}")
    match meta:
        case {"artifact_publish": False}:  # This reads only false, not a 0.
            pass
        case _:
            problems.append("artifact_publish must be false")
    return problems
