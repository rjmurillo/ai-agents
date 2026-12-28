"""The frozen recheck definitions, read from a commit the checked change cannot reach (issue #8520).

A definition says which paths it covers and how to exercise them after the merge. The
worker of a pull request can edit any file in it, so the definitions never come from
the change itself: when a merge touches a protected path, they come from its parent.
"""

from __future__ import annotations

import json
import re
from pathlib import PurePosixPath
from typing import TYPE_CHECKING, NamedTuple, cast

from scripts.recheck.tools import RecheckError, git

if TYPE_CHECKING:
    from collections.abc import Callable, Iterable, Mapping
    from pathlib import Path

    from scripts.recheck.rows import Json, RawDefinition, Step

SUITE = "evals/post-merge-recheck"
DEFINITIONS = f"{SUITE}/definitions.json"
#: A merge that touches one of these could change how it is checked.
PROTECTED = (
    f"{SUITE}/",
    "scripts/__init__.py",
    "scripts/recheck/",
    "scripts/ci/post_merge_recheck.py",
    "scripts/redact_secrets.py",
    "scripts/ci/merge_tree_materialization.py",
    "scripts/cli_exec.py",
    ".github/workflows/post-merge-recheck.yml",
)

STEPS, EACH_FILE, SCHEDULED = "steps", "each-file", "scheduled"
#: The protected scripts as import paths.
MODULES = tuple(item.removesuffix(".py") for item in PROTECTED if item.endswith(".py"))
#: The folders that Python imports on the way to a protected script.
PACKAGES = {str(folder) for item in MODULES for folder in PurePosixPath(item).parents} - {"."}
KINDS = (STEPS, EACH_FILE, SCHEDULED)


class Definition(NamedTuple):
    """One recheck: what it covers, and what it does."""

    id: str
    kind: str
    touches: tuple[str, ...]
    #: The condition the recheck adds over the pre-merge gates, for the report.
    condition: str
    steps: tuple[Step, ...]
    workflow: str | None
    #: ``each-file`` skips a file whose text lacks one of these.
    needs_text: tuple[str, ...]
    #: The recheck does not apply to a commit that lacks one of these files.
    needs_files: tuple[str, ...]


def changed_files(repo: Path, merge: str) -> list[str]:
    """
    Returns:
        Each path the merge commit changed on ``main``, both sides of a rename.
    """
    listed = git(repo, "diff", "--name-only", "--no-renames", "-z", f"{merge}^1", merge)
    return [path for path in listed.split("\0") if path]


def module_names(paths: Iterable[str]) -> set[str]:
    """
    Returns:
        Each name that can import one of these files, from any folder above it.
    """
    found = set()
    for path in paths:
        parts = path.removesuffix(".py").removesuffix("/__init__").split("/")
        if path.endswith(".py"):
            found |= {".".join(parts[start:]) for start in range(len(parts))}
    return found


def gone_modules(repo: Path, merge: str) -> set[str]:
    """
    Returns:
        The names of the modules that the merge removed and that no file has now.
    """
    flags = ("--name-only", "--no-renames", "--diff-filter=D", "-z")
    deleted = module_names(git(repo, "diff", *flags, f"{merge}^1", merge).split("\0"))
    if not deleted:
        return deleted
    kept = git(repo, "ls-tree", "-r", "--name-only", "-z", merge).split("\0")
    return deleted - module_names(kept)


def stopped_files(definition: Definition, repo: Path, merge: str, files: list[str]) -> list[str]:
    """Find the files that a merge took out of a definition.

    The merge deleted the file, or took away a text that ``needs_text`` names.

    Returns:
        Each file the definition covers on the parent and not on the merge.
    """

    def applies(commit: str, path: str) -> bool:
        found = git(repo, "ls-tree", "--name-only", "-z", commit, "--", path)
        text = git(repo, "show", f"{commit}:{path}") if found and definition.needs_text else ""
        return bool(found) and all(part in text for part in definition.needs_text)

    return [path for path in files if applies(f"{merge}^1", path) and not applies(merge, path)]


def is_protected(path: str) -> bool:
    """
    Returns:
        Whether a path holds the recheck itself, or a file that Python imports in its
        place or before it: a package, a compiled or cached module, or a parent ``__init__``.
    """
    file = PurePosixPath(path)
    folder = file.parent.parent if file.parent.name == "__pycache__" else file.parent
    name = str(folder / (file.name.split(".")[0] or file.name))
    before = {*MODULES, *PACKAGES, *(f"{folder}/__init__" for folder in PACKAGES)}
    return name in before or path.startswith((*PROTECTED, *(f"{item}/" for item in MODULES)))


def trusted_commit(repo: Path, merge: str, tip: str) -> str:
    """Choose the commit that supplies the definitions.

    The tip of ``main`` normally has them. A merge that changed the recheck is checked
    with the definitions from before it, so its worker does not write its own check.

    Returns:
        The commit whose definitions check a merge.
    """
    chosen = f"{merge}^1" if any(map(is_protected, changed_files(repo, merge))) else tip
    return git(repo, "rev-parse", "--verify", f"{chosen}^{{commit}}").strip()


def pattern_of(glob: str) -> re.Pattern[str]:
    """Compile a path glob: ``**/`` crosses folders and may be empty, ``*`` does not cross.

    Returns:
        The pattern that matches a whole path.
    """
    parts = re.split(r"(\*\*/|\*\*|\*)", glob)
    known = {"**/": "(?:.*/)?", "**": ".*", "*": "[^/]*"}
    return re.compile("".join(known.get(part, re.escape(part)) for part in parts) + r"\Z")


def covered(definition: Definition, files: list[str]) -> list[str]:
    """
    Returns:
        The changed files that a definition covers.
    """
    patterns = [pattern_of(glob) for glob in definition.touches]
    return [path for path in files if any(pattern.match(path) for pattern in patterns)]


def is_text(value: Json) -> bool:
    return isinstance(value, str) and bool(value)


def is_texts(value: Json) -> bool:
    return isinstance(value, list) and bool(value) and all(map(is_text, value))


def is_files(value: Json) -> bool:
    return isinstance(value, dict) and bool(value) and all(map(is_text, value.values()))


def is_exit(value: Json) -> bool:
    return isinstance(value, int) and f"{value}".isdecimal()


def has_only(value: Json, fields: Mapping[str, Callable[[Json], bool]]) -> bool:
    """A misspelled field would check nothing, so an unknown name is as wrong as a bad value.

    Returns:
        Whether a value is an object with known fields that all have the right shape.
    """
    return isinstance(value, dict) and all(
        name in fields and fields[name](item) for name, item in value.items()
    )


def is_expect(value: Json) -> bool:
    return has_only(value, EXPECT_FIELDS)


def is_steps(value: Json) -> bool:
    return isinstance(value, list) and all(
        isinstance(step, dict) and {"name", "run"} <= step.keys() and has_only(step, STEP_FIELDS)
        for step in value
    )


EXPECT_FIELDS: Mapping[str, Callable[[Json], bool]] = {
    "exit": is_exit,
    "stdout_has": is_texts,
    "stdout_lacks": is_texts,
    "stderr_has": is_texts,
    "stderr_lacks": is_texts,
}
STEP_FIELDS: Mapping[str, Callable[[Json], bool]] = {
    "name": is_text,
    "run": is_texts,
    "stdin": is_text,
    "write": is_files,
    "append": is_files,
    "expect": is_expect,
}
DEFINITION_FIELDS: Mapping[str, Callable[[Json], bool]] = {
    "id": is_text,
    "kind": is_text,
    "touches": is_texts,
    "condition": is_text,
    "steps": is_steps,
    "workflow": is_text,
    "needs_text": is_texts,
    "needs_files": is_texts,
}


def has_own_names(raw: RawDefinition) -> bool:
    """Two steps with one name would share one result.

    Returns:
        Whether each step has its own name, and one per file when it runs for each file.
    """
    names = [step["name"] for step in raw.get("steps", ())]
    per_file = raw["kind"] == EACH_FILE
    return len(set(names)) == len(names) and not (
        per_file and any("{file}" not in name for name in names)
    )


def read_definition(raw: RawDefinition) -> Definition:
    """Check one definition.

    Returns:
        The checked definition.

    Raises:
        RecheckError: A field is missing or has the wrong shape.
    """
    kind = raw.get("kind")
    usable = (
        {"id", "kind", "touches", "condition"} <= raw.keys()
        and has_only(cast("Json", raw), DEFINITION_FIELDS)
        and kind in KINDS
        and bool(raw.get("workflow") if kind == SCHEDULED else raw.get("steps"))
        and has_own_names(raw)
    )
    if not usable:
        message = f"the definition {raw.get('id')!r} is not usable"
        raise RecheckError(message)
    return Definition(
        raw["id"],
        raw["kind"],
        tuple(raw["touches"]),
        raw["condition"],
        tuple(raw.get("steps", ())),
        raw.get("workflow"),
        tuple(raw.get("needs_text", ())),
        tuple(raw.get("needs_files", ())),
    )


def replaced(repo: Path, merge: str, files: list[str], now: list[Definition]) -> list[Definition]:
    """
    Returns:
        The definitions that covered a merge when it landed, and that changed since then.
    """
    parent = f"{merge}^1"
    if not git(repo, "ls-tree", "--name-only", parent, "--", DEFINITIONS):
        return []
    old = load_definitions(repo, parent)
    return [item for item in old if item not in now and covered(item, files)]


def load_definitions(repo: Path, commit: str) -> list[Definition]:
    """
    Returns:
        The definitions that a commit holds.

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
