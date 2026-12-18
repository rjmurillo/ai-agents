"""The ``check-paths`` subcommand: fail when a fix touches a path the loop protects.

The protected list comes from the blueprint at the merge base with a trusted ref
(default ``origin/main``), never from ``--base`` and never from the working tree. The
eval commit (``--base``) is agent-chosen, so a branch could commit a blueprint edit
there and pass. Two diffs are checked:

* ``branch``: ``<base>...HEAD`` plus uncommitted and untracked paths touch no protected path.
* ``eval-commits``: ``<merge-base>..<base>`` touches protected paths only under ``evals/``.

``--base`` must descend from the merge base.
"""

from __future__ import annotations

import re
from typing import TYPE_CHECKING, NamedTuple, TypedDict, cast

import yaml

from scripts.ci.merge_tree_materialization import run_git
from scripts.factory.loop_core import (
    EXIT_CONFIG,
    EXIT_EXTERNAL,
    EXIT_LOGIC,
    EXIT_OK,
    REPO_ROOT,
    Json,
    JsonObject,
    LoopError,
    blueprint_repo_path,
    schema_errors,
)

if TYPE_CHECKING:
    import argparse
    from collections.abc import Sequence
    from pathlib import Path

EVAL_ROOT_PATTERNS = ("evals/**",)
SOURCE_BRANCH = "branch"
SOURCE_EVAL = "eval-commits"
GIT_ERROR_RC = 1

PROTECTED_SCHEMA: JsonObject = {
    "type": "object",
    "required": ["config"],
    "properties": {
        "config": {
            "type": "object",
            "required": ["protected_paths"],
            "properties": {
                "protected_paths": {"type": "array", "minItems": 1, "items": {"type": "string"}}
            },
        }
    },
}


class ProtectedConfig(TypedDict):
    protected_paths: list[str]


class ProtectedBlueprint(TypedDict):
    config: ProtectedConfig


class GitResult(NamedTuple):
    returncode: int
    stdout: str
    stderr: str


GLOB_TOKENS = (("**/", "(?:.*/)?"), ("**", ".*"), ("*", "[^/]*"), ("?", "[^/]"))


def glob_to_regex(pattern: str) -> re.Pattern[str]:
    """Translate a protected-path glob. ``**/`` spans directories, ``dir/**`` covers the tree.

    Returns:
        The regular expression source for the glob.
    """
    out: list[str] = []
    i = 0
    while i < len(pattern):
        token = next((item for item in GLOB_TOKENS if pattern.startswith(item[0], i)), None)
        literal, expression = token or (pattern[i], re.escape(pattern[i]))
        out.append(expression)
        i += len(literal)
    return re.compile("".join(out))


def match_protected(path: str, patterns: Sequence[str]) -> str | None:
    """Return the first pattern that covers ``path``, or None.

    Returns:
        The matching pattern, or None.
    """
    normalized = path.removeprefix("./")
    return next(
        (pattern for pattern in patterns if glob_to_regex(pattern).fullmatch(normalized)), None
    )


def git(cwd: Path, *argv: str) -> GitResult:
    result = run_git(cwd, *argv)
    return GitResult(result.returncode, result.stdout, result.stderr)


def _check_ref(ref: str) -> None:
    if not ref or ref.startswith("-"):
        raise LoopError(EXIT_LOGIC, f"invalid git ref {ref!r}")


def git_paths(cwd: Path, *argv: str) -> list[str]:
    """Run git with ``-z`` output and split it on NUL.

    Args:
        cwd: The repository directory.
        *argv: The git arguments, ending in an option that prints NUL-separated paths.

    Returns:
        The paths.

    Raises:
        LoopError: Exit 3 when git fails.
    """
    result = git(cwd, *argv)
    if result.returncode:
        raise LoopError(EXIT_EXTERNAL, f"git {' '.join(argv)} failed: {result.stderr.strip()}")
    return [line for line in result.stdout.split("\0") if line]


def resolve_merge_base(trusted_ref: str, cwd: Path) -> str:
    """Return ``git merge-base <trusted_ref> HEAD``.

    Args:
        trusted_ref: The trusted ref, such as ``origin/main``.
        cwd: The repository directory.

    Returns:
        The merge-base commit.

    Raises:
        LoopError: Exit 2 when the ref cannot be resolved.
    """
    _check_ref(trusted_ref)
    result = git(cwd, "merge-base", trusted_ref, "HEAD")
    if result.returncode:
        raise LoopError(
            EXIT_CONFIG, f"cannot find the merge base with {trusted_ref}: {result.stderr.strip()}"
        )
    return result.stdout.strip()


def require_descendant(merge_base: str, base: str, cwd: Path) -> None:
    """Check that ``base`` descends from ``merge_base``.

    Args:
        merge_base: The merge-base commit.
        base: The eval commit.
        cwd: The repository directory.

    Raises:
        LoopError: Exit 1 when ``base`` is not a descendant, exit 3 when git fails.
    """
    _check_ref(base)
    result = git(cwd, "merge-base", "--is-ancestor", merge_base, base)
    if result.returncode:
        not_descendant = result.returncode == GIT_ERROR_RC
        code = EXIT_LOGIC if not_descendant else EXIT_EXTERNAL
        message = (
            f"base {base} is not a descendant of the merge base {merge_base}"
            if not_descendant
            else f"cannot compare {base} with {merge_base}: {result.stderr.strip()}"
        )
        raise LoopError(code, message)


def branch_changes(base: str, cwd: Path) -> list[str]:
    """List paths changed after the eval commit: committed, uncommitted, and untracked.

    ``--no-renames`` lists the old path of a rename, so moving a file out of a
    protected directory is still caught.

    Args:
        base: The eval commit.
        cwd: The repository directory.

    Returns:
        The sorted unique paths.
    """
    _check_ref(base)
    diff = ["diff", "--name-only", "--no-renames", "-z"]
    found = {
        *git_paths(cwd, *diff, f"{base}...HEAD"),
        *git_paths(cwd, *diff, "HEAD"),
        *git_paths(cwd, "ls-files", "--others", "--exclude-standard", "-z"),
    }
    return sorted(found)


def eval_commit_changes(merge_base: str, base: str, cwd: Path) -> list[str]:
    """List paths changed by the eval commits, ``<merge-base>..<base>``.

    Returns:
        Sorted repository-relative paths.
    """
    paths = git_paths(cwd, "diff", "--name-only", "--no-renames", "-z", f"{merge_base}..{base}")
    return sorted(paths)


def load_protected_paths(ref: str, blueprint: Path, cwd: Path) -> list[str]:
    """Read ``config.protected_paths`` from the blueprint as committed at ``ref``.

    Args:
        ref: A commit, normally the merge base with the trusted ref.
        blueprint: The blueprint path inside the repository.
        cwd: The repository directory.

    Returns:
        The protected globs.

    Raises:
        LoopError: Exit 2 when the ref has no blueprint or its list is unusable.
    """
    _check_ref(ref)
    rel = blueprint_repo_path(blueprint)
    result = git(cwd, "show", f"{ref}:{rel}")
    if result.returncode:
        raise LoopError(
            EXIT_CONFIG, f"ref {ref} has no blueprint at {rel}: {result.stderr.strip()}"
        )
    try:
        data: Json = yaml.safe_load(result.stdout)
    except yaml.YAMLError as exc:
        raise LoopError(EXIT_CONFIG, "the trusted blueprint is not valid YAML") from exc
    errors = schema_errors(PROTECTED_SCHEMA, data)
    if errors:
        raise LoopError(
            EXIT_CONFIG,
            f"the trusted blueprint at {ref}:{rel} has no usable protected_paths",
            errors,
        )
    return cast("ProtectedBlueprint", data)["config"]["protected_paths"]


def find_offenders(
    paths: Sequence[str], patterns: Sequence[str], source: str, exempt: Sequence[str] = ()
) -> list[JsonObject]:
    """Return the paths that match a protected pattern and no exempt pattern.

    Args:
        paths: The changed paths.
        patterns: The protected globs.
        source: Which diff the paths came from.
        exempt: Globs that allow a path even when protected.

    Returns:
        One ``path``, ``pattern``, ``diff`` object per offender.
    """
    hits = [(path, match_protected(path, patterns)) for path in paths]
    return [
        {"path": path, "pattern": pattern, "diff": source}
        for path, pattern in hits
        if pattern and not match_protected(path, exempt)
    ]


def cmd_check_paths(args: argparse.Namespace) -> tuple[int, JsonObject]:
    base: str = args.base
    merge_base = resolve_merge_base(args.trusted_ref, REPO_ROOT)
    patterns = load_protected_paths(merge_base, args.blueprint, REPO_ROOT)
    require_descendant(merge_base, base, REPO_ROOT)
    branch_paths = branch_changes(base, REPO_ROOT)
    eval_paths = eval_commit_changes(merge_base, base, REPO_ROOT)
    offending = [
        *find_offenders(branch_paths, patterns, SOURCE_BRANCH),
        *find_offenders(eval_paths, patterns, SOURCE_EVAL, EVAL_ROOT_PATTERNS),
    ]
    payload: JsonObject = {
        "base": base,
        "trusted_ref": args.trusted_ref,
        "merge_base": merge_base,
        "protected_from": f"{merge_base}:{blueprint_repo_path(args.blueprint)}",
        "checked": {SOURCE_BRANCH: len(branch_paths), SOURCE_EVAL: len(eval_paths)},
        "offending": cast("Json", offending),
    }
    return (EXIT_LOGIC if offending else EXIT_OK), payload
