"""The frozen recheck definitions, read from a commit the checked change cannot reach (issue #8520).

A definition says which paths it covers and how to exercise them after the merge. The
worker of a pull request can edit any file in it, so the definitions never come from
the change itself: when a merge touches a protected path, they come from its parent.
"""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import TYPE_CHECKING, Any, NamedTuple

from scripts.recheck.tools import RecheckError, git

if TYPE_CHECKING:
    from collections.abc import Iterable

SUITE = "evals/post-merge-recheck"
DEFINITIONS = f"{SUITE}/definitions.json"
#: A merge that touches one of these could change how it is checked.
PROTECTED = (
    f"{SUITE}/",
    "scripts/recheck/",
    "scripts/ci/post_merge_recheck.py",
    "scripts/redact_secrets.py",
    ".github/workflows/post-merge-recheck.yml",
)

STEPS, EACH_FILE, SCHEDULED = "steps", "each-file", "scheduled"
KINDS = (STEPS, EACH_FILE, SCHEDULED)


class Definition(NamedTuple):
    """One recheck: what it covers, and what it does."""

    id: str
    kind: str
    touches: tuple[str, ...]
    #: The condition the recheck adds over the pre-merge gates, for the report.
    condition: str
    steps: tuple[dict[str, Any], ...]
    workflow: str | None
    #: ``each-file`` skips a file whose text lacks one of these.
    needs_text: tuple[str, ...]
    #: The recheck does not apply to a commit that lacks one of these files.
    needs_files: tuple[str, ...]


def changed_files(repo: Path, merge: str) -> list[str]:
    """Return each path the merge commit changed on ``main``, both sides of a rename."""
    listed = git(repo, "diff", "--name-only", "--no-renames", "-z", f"{merge}^1", merge)
    return [path for path in listed.split("\0") if path]


def module_names(paths: Iterable[str]) -> set[str]:
    """Return each name that can import one of these files, from any folder above it."""
    found = set()
    for path in paths:
        parts = path.removesuffix(".py").removesuffix("/__init__").split("/")
        if path.endswith(".py"):
            found |= {".".join(parts[start:]) for start in range(len(parts))}
    return found


def gone_modules(repo: Path, merge: str) -> set[str]:
    """Return the names of the modules that the merge removed and that no file has now."""
    flags = ("--name-only", "--no-renames", "--diff-filter=D", "-z")
    deleted = module_names(git(repo, "diff", *flags, f"{merge}^1", merge).split("\0"))
    if not deleted:
        return deleted
    kept = git(repo, "ls-tree", "-r", "--name-only", "-z", merge).split("\0")
    return deleted - module_names(kept)


def stopped_files(definition: Definition, repo: Path, merge: str, files: list[str]) -> list[str]:
    """Return each file the definition covers on the parent and not on the merge.

    The merge deleted it, or took away a text that ``needs_text`` names.
    """

    def applies(commit: str, path: str) -> bool:
        if not git(repo, "ls-tree", "--name-only", "-z", commit, "--", path):
            return False
        text = git(repo, "show", f"{commit}:{path}") if definition.needs_text else ""
        return all(part in text for part in definition.needs_text)

    return [path for path in files if applies(f"{merge}^1", path) and not applies(merge, path)]


def is_protected(path: str) -> bool:
    """Say whether a path holds the recheck itself."""
    return any(path == item or path.startswith(item) for item in PROTECTED)


def trusted_commit(repo: Path, merge: str, tip: str) -> str:
    """Return the commit whose definitions check a merge.

    The tip of ``main`` normally has them. A merge that changed the recheck is checked
    with the definitions from before it, so its worker does not write its own check.
    """
    chosen = f"{merge}^1" if any(map(is_protected, changed_files(repo, merge))) else tip
    return git(repo, "rev-parse", "--verify", f"{chosen}^{{commit}}").strip()


def pattern_of(glob: str) -> re.Pattern[str]:
    """Compile a path glob: ``**/`` crosses folders and may be empty, ``*`` does not cross."""
    parts = re.split(r"(\*\*/|\*\*|\*)", glob)
    known = {"**/": "(?:.*/)?", "**": ".*", "*": "[^/]*"}
    return re.compile("".join(known.get(part, re.escape(part)) for part in parts) + r"\Z")


def covered(definition: Definition, files: list[str]) -> list[str]:
    """Return the changed files that a definition covers."""
    patterns = [pattern_of(glob) for glob in definition.touches]
    return [path for path in files if any(pattern.match(path) for pattern in patterns)]


def read_definition(raw: dict[str, Any]) -> Definition:
    """Check one definition.

    Raises:
        RecheckError: A field is missing or has the wrong shape.
    """
    name, kind = raw.get("id"), raw.get("kind")
    touches, steps = raw.get("touches"), raw.get("steps", [])
    usable = (
        isinstance(name, str)
        and kind in KINDS
        and isinstance(raw.get("condition"), str)
        and isinstance(touches, list)
        and bool(touches)
        and isinstance(steps, list)
        and all(
            isinstance(step, dict)
            and step.get("run")
            and step.get("name")
            and isinstance(step.get("expect", {}), dict)
            for step in steps
        )
        and (isinstance(raw.get("workflow"), str) if kind == SCHEDULED else bool(steps))
    )
    if not usable:
        message = f"the definition {name!r} is not usable"
        raise RecheckError(message)
    return Definition(
        str(name),
        str(kind),
        tuple(touches or ()),
        str(raw["condition"]),
        tuple(steps),
        raw.get("workflow"),
        tuple(raw.get("needs_text", ())),
        tuple(raw.get("needs_files", ())),
    )


def load_definitions(repo: Path, commit: str) -> list[Definition]:
    """Return the definitions that a commit holds.

    Raises:
        RecheckError: The commit has no usable definitions, or an id repeats.
    """
    text = git(repo, "show", f"{commit}:{DEFINITIONS}")
    try:
        rows = json.loads(text)["definitions"]
        found = [read_definition(row) for row in rows]
    except (json.JSONDecodeError, KeyError, TypeError, AttributeError) as exc:
        message = f"{DEFINITIONS} at {commit} is not readable: {exc}"
        raise RecheckError(message) from exc
    if len({item.id for item in found}) != len(found):
        message = f"{DEFINITIONS} at {commit} repeats an id"
        raise RecheckError(message)
    return found
