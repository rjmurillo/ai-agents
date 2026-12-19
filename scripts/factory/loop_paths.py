"""The ``check-paths`` subcommand: fail when a fix touches a path the loop protects.

The protected list comes from the blueprint committed at the trusted ref itself
(default ``origin/main``), never from the working tree, ``--base`` or a merge base.
The trusted ref must resolve to exactly ``refs/remotes/origin/main``, and its commit
must equal the one ``git ls-remote origin refs/heads/main`` reports. That commit id,
not the ref name, feeds every later git call, so neither a pushed branch nor a repointed
local ref can supply the list. CI enforcement is out of scope.
Every range is a tree diff, so the content a merge commit adds is visible. Two
checks run:

* ``eval-commits``: ``git diff <E> <base>`` with ``E = merge-base(base, trusted)``.
  Every path must be under ``evals/``.
* ``branch``: ``git diff <T> <C>`` where ``T`` is the tree of
  ``git merge-tree --write-tree <base> <trusted>`` (the eval commit merged with the
  current trusted ref) and ``C`` is the tree of ``git merge-tree --write-tree HEAD
  <trusted>`` (the candidate as it would apply onto the trusted ref). Uncommitted and
  untracked paths are added. A file the trusted ref changed after ``--base`` is in both
  trees, so a candidate that never touched it is not flagged. A clean merge of the trusted
  ref into the branch adds nothing. A fix edit or an evil merge shows up. None of these
  paths may match a protected pattern. A conflict in either merge exits 1.

``--base`` must be a strict ancestor of ``HEAD``.
"""

from __future__ import annotations

import re
from pathlib import Path
from typing import TYPE_CHECKING, NamedTuple, TypedDict, cast

import yaml

from scripts.ci.merge_tree_materialization import run_git
from scripts.factory.loop_core import (
    DEFAULT_BLUEPRINT,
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
from scripts.factory.loop_remote import GIT_MISSING_MESSAGE, remote_main_sha

if TYPE_CHECKING:
    import argparse
    from collections.abc import Sequence

EVAL_ROOT_PATTERNS = ("evals/**",)
SOURCE_BRANCH = "branch"
SOURCE_EVAL = "eval-commits"
OUTSIDE_EVALS = "outside evals/**"
EXISTING_EVAL = "changes a file that exists at the merge base"
GIT_ERROR_RC = 1
MAIN_REF = "refs/remotes/origin/main"
STALE_REASON = "stale_ref"
CONFLICT_CODE = "merge_conflict"
STALE_MESSAGE = "local origin/main differs from the remote; run git fetch origin"
GIT_LAUNCH_FAILED_RC = 127
CONTROL_CHARACTERS = "control character in path"
CONTROL_LIMIT = 32
DELETE_CHARACTER = 127
CONFLICT_REASON = "the merge conflicts, so the branch must be rebuilt on the current trusted ref"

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
FACTORY_TREE = ".project-toolkit/factory/**"
DIRECTOR_CHARTER = ".project-toolkit/factory/director.md"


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
    return re.compile("".join(out), re.DOTALL)


def match_protected(path: str, patterns: Sequence[str]) -> str | None:
    """Return the first pattern that covers ``path``, or None.

    Returns:
        The matching pattern, or None.
    """
    normalized = path.removeprefix("./")
    return next(
        (
            pattern
            for pattern in patterns
            if (normalized, pattern) != (DIRECTOR_CHARTER, FACTORY_TREE)
            and glob_to_regex(pattern).fullmatch(normalized)
        ),
        None,
    )


def git(cwd: Path, *argv: str) -> GitResult:
    result = run_git(cwd, *argv)
    if result.returncode == GIT_LAUNCH_FAILED_RC:
        raise LoopError(EXIT_CONFIG, GIT_MISSING_MESSAGE)
    return GitResult(result.returncode, result.stdout, result.stderr)


def _check_ref(ref: str) -> None:
    if not ref or ref.startswith("-"):
        raise LoopError(EXIT_CONFIG, f"invalid git ref {ref!r}")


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


def resolve_merge_base(upstream_ref: str, rev: str, cwd: Path) -> str:
    """Return ``git merge-base <upstream_ref> <rev>``.

    Args:
        upstream_ref: The trusted ref, such as ``origin/main``.
        rev: The commit whose fork point is wanted, normally the eval commit.
        cwd: The repository directory.

    Returns:
        The merge-base commit.

    Raises:
        LoopError: Exit 2 when no merge base exists.
    """
    _check_ref(upstream_ref)
    _check_ref(rev)
    result = git(cwd, "merge-base", upstream_ref, rev)
    if result.returncode:
        raise LoopError(
            EXIT_CONFIG, f"cannot find the merge base with {upstream_ref}: {result.stderr.strip()}"
        )
    return result.stdout.strip()


def _rev_parse(rev: str, cwd: Path, failure_code: int = EXIT_EXTERNAL) -> str:
    _check_ref(rev)
    result = git(cwd, "rev-parse", "--verify", f"{rev}^{{commit}}")
    if result.returncode:
        raise LoopError(failure_code, f"cannot resolve {rev}: {result.stderr.strip()}")
    return result.stdout.strip()


def require_strict_ancestor(base: str, cwd: Path) -> str:
    """Check that ``base`` is a commit strictly before ``HEAD``.

    ``--base HEAD`` is refused: it would leave the fix diff empty and let fix commits
    pass as eval commits.

    Args:
        base: The eval commit.
        cwd: The repository directory.

    Returns:
        The full commit id of ``base``.

    Raises:
        LoopError: Exit 2 when ``base`` is option-like or does not resolve, exit 1 when it
            is ``HEAD`` or not an ancestor of ``HEAD``, exit 3 when git fails.
    """
    commit = _rev_parse(base, cwd, EXIT_CONFIG)
    if commit == _rev_parse("HEAD", cwd):
        raise LoopError(EXIT_LOGIC, f"base {base} is HEAD; the eval commit must come before it")
    result = git(cwd, "merge-base", "--is-ancestor", commit, "HEAD")
    if result.returncode:
        unrelated = result.returncode == GIT_ERROR_RC
        code = EXIT_LOGIC if unrelated else EXIT_EXTERNAL
        reason = "not an ancestor of HEAD" if unrelated else result.stderr.strip()
        raise LoopError(code, f"base {base} cannot be used: {reason}")
    return commit


def resolve_trusted_ref(ref: str, cwd: Path) -> str:
    """Resolve ``ref`` and accept only the exact name ``refs/remotes/origin/main``.

    ``git rev-parse --symbolic-full-name`` prints the ref a name resolves to, so a local
    branch called ``origin/main`` resolves to ``refs/heads/origin/main`` and is refused.
    So is ``origin/feature`` and a commit id.

    Args:
        ref: The ``--trusted-ref`` value.
        cwd: The repository directory.

    Returns:
        The commit id the local ref points at.

    Raises:
        LoopError: Exit 2 when ``ref`` does not resolve to exactly ``MAIN_REF``,
            exit 3 when git cannot read the commit.
    """
    _check_ref(ref)
    result = git(cwd, "rev-parse", "--symbolic-full-name", ref)
    if result.returncode or result.stdout.strip() != MAIN_REF:
        raise LoopError(EXIT_CONFIG, f"trusted ref {ref!r} does not resolve to {MAIN_REF}")
    return _rev_parse(MAIN_REF, cwd)


def verified_trusted_sha(ref: str, cwd: Path) -> str:
    """Return the trusted commit id after the local ref matched the remote.

    Args:
        ref: The ``--trusted-ref`` value.
        cwd: The repository directory.

    Returns:
        The commit id the remote reports for ``main``.

    Raises:
        LoopError: Exit 2 for a wrong ref name, exit 1 when the local ref differs from
            the remote, exit 3 when the remote cannot be read.
    """
    local = resolve_trusted_ref(ref, cwd)
    remote = remote_main_sha(cwd)
    if local != remote:
        raise LoopError(EXIT_LOGIC, STALE_MESSAGE, reason=STALE_REASON)
    return remote


def _tree_diff(cwd: Path, *revs: str) -> list[str]:
    return git_paths(cwd, "diff", "--name-only", "--no-renames", "-z", *revs)


def expected_tree(base: str, upstream_ref: str, cwd: Path) -> str:
    """Build the tree of the eval commit merged with the current trusted ref.

    Args:
        base: The eval commit.
        upstream_ref: The trusted ref.
        cwd: The repository directory.

    Returns:
        The tree object id from ``git merge-tree --write-tree``.

    Raises:
        LoopError: Exit 1 when the merge conflicts, exit 3 when git fails.
    """
    _check_ref(base)
    _check_ref(upstream_ref)
    result = git(cwd, "merge-tree", "--write-tree", base, upstream_ref)
    if result.returncode:
        # Exit 1 with a tree id on stdout is a conflict. Exit 1 with no stdout is a bad ref.
        conflict = result.returncode == GIT_ERROR_RC and bool(result.stdout.strip())
        code = EXIT_LOGIC if conflict else EXIT_EXTERNAL
        reason = CONFLICT_REASON if conflict else result.stderr.strip()
        raise LoopError(
            code,
            f"cannot build the expected tree for {base}: {reason}",
            reason=CONFLICT_CODE if conflict else None,
        )
    return result.stdout.splitlines()[0]


def branch_changes(expected: str, candidate: str, cwd: Path) -> list[str]:
    """List the paths the fix changed, as it would apply onto the trusted ref.

    The paths are the tree diff ``<expected> <candidate>`` (merge commits included),
    the uncommitted paths, the staged paths (a staged edit whose working copy was
    restored still ships with the next commit), and the untracked paths.
    ``--no-renames`` lists the old path of a rename, so moving a file out of a
    protected directory is still caught.

    Args:
        expected: The eval commit merged with the trusted ref.
        candidate: ``HEAD`` merged with the trusted ref.
        cwd: The repository directory.

    Returns:
        The sorted unique paths.
    """
    _check_ref(expected)
    _check_ref(candidate)
    found = {
        *_tree_diff(cwd, expected, candidate),
        *_tree_diff(cwd, "HEAD"),
        *git_paths(cwd, "diff", "--cached", "--name-only", "--no-renames", "-z", "HEAD"),
        *git_paths(cwd, "ls-files", "--others", "--exclude-standard", "-z"),
    }
    return sorted(found)


def eval_commit_changes(merge_base: str, base: str, cwd: Path) -> list[str]:
    """List every path that differs between ``merge_base`` and ``base``.

    A tree diff, so a merge commit in the range cannot hide the content it adds.

    Returns:
        Sorted repository-relative paths.
    """
    _check_ref(merge_base)
    _check_ref(base)
    return sorted(set(_tree_diff(cwd, merge_base, base)))


def eval_existing_changes(merge_base: str, base: str, cwd: Path) -> list[str]:
    """List the paths the eval range modifies, deletes, or retypes.

    These paths exist at ``merge_base``. A new eval adds a path and appears in neither
    list below; a rename shows as a delete of the old path plus an add.

    Returns:
        Sorted repository-relative paths.
    """
    _check_ref(merge_base)
    _check_ref(base)
    paths = git_paths(
        cwd, "diff", "--diff-filter=MDT", "--name-only", "--no-renames", "-z", merge_base, base
    )
    return sorted(set(paths))


def load_protected_paths(ref: str, blueprint: Path, cwd: Path) -> list[str]:
    """Read ``config.protected_paths`` from the blueprint as committed at ``ref``.

    Args:
        ref: The trusted ref.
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


def has_control_character(path: str) -> bool:
    """Tell whether a path holds a control character (code below 32, or 127).

    Returns:
        True when the path holds one. Such a path is never a legitimate change.
    """
    return any(ord(char) < CONTROL_LIMIT or ord(char) == DELETE_CHARACTER for char in path)


def find_offenders(paths: Sequence[str], patterns: Sequence[str], source: str) -> list[JsonObject]:
    """Return the paths that match a protected pattern.

    Args:
        paths: The changed paths.
        patterns: The protected globs.
        source: Which diff the paths came from.

    Returns:
        One ``path``, ``pattern``, ``diff`` object per offender. A path with a control
        character is an offender whatever the globs say, with the pattern
        ``CONTROL_CHARACTERS``: git quotes such names, and a glob must not decide them.
    """
    hits = [
        (
            path,
            CONTROL_CHARACTERS if has_control_character(path) else match_protected(path, patterns),
        )
        for path in paths
    ]
    return [{"path": path, "pattern": pattern, "diff": source} for path, pattern in hits if pattern]


def _eval_range_reason(path: str, existing: frozenset[str]) -> str | None:
    if has_control_character(path):
        return CONTROL_CHARACTERS
    if not match_protected(path, EVAL_ROOT_PATTERNS):
        return OUTSIDE_EVALS
    return EXISTING_EVAL if path in existing else None


def find_non_eval_paths(paths: Sequence[str], existing: Sequence[str] = ()) -> list[JsonObject]:
    """Return the eval-commit paths that are not a new file under ``evals/``.

    The eval range is an allowlist: a new eval is the only change it may carry.
    Anything else could degrade the code under test before the baseline is taken.

    Args:
        paths: The paths the eval commits touched.
        existing: The subset of ``paths`` that exist at the merge base, so the range
            modifies or deletes them.

    Returns:
        One ``path``, ``pattern``, ``diff`` object per rejected path. The pattern names
        the reason: a control character, a path outside ``evals/``, or an existing file.
    """
    known = frozenset(existing)
    reasons = [(path, _eval_range_reason(path, known)) for path in paths]
    return [
        {"path": path, "pattern": reason, "diff": SOURCE_EVAL} for path, reason in reasons if reason
    ]


def cmd_check_paths(args: argparse.Namespace) -> tuple[int, JsonObject]:
    if Path(args.blueprint).resolve() != DEFAULT_BLUEPRINT.resolve():
        message = "check-paths reads the protected list from the default blueprint only"
        raise LoopError(EXIT_CONFIG, message)
    vetted = verified_trusted_sha(args.upstream_ref, REPO_ROOT)
    patterns = load_protected_paths(vetted, DEFAULT_BLUEPRINT, REPO_ROOT)
    base = require_strict_ancestor(args.base, REPO_ROOT)
    merge_base = resolve_merge_base(vetted, base, REPO_ROOT)
    eval_paths = eval_commit_changes(merge_base, base, REPO_ROOT)
    tree = expected_tree(base, vetted, REPO_ROOT)
    candidate = expected_tree("HEAD", vetted, REPO_ROOT)
    branch_paths = branch_changes(tree, candidate, REPO_ROOT)
    offending = [
        *find_offenders(branch_paths, patterns, SOURCE_BRANCH),
        *find_non_eval_paths(eval_paths, eval_existing_changes(merge_base, base, REPO_ROOT)),
    ]
    payload: JsonObject = {
        "base": base,
        "trusted_ref": args.upstream_ref,
        "trusted_sha": vetted,
        "merge_base": merge_base,
        "expected_tree": tree,
        "candidate_tree": candidate,
        "protected_from": f"{vetted}:{blueprint_repo_path(DEFAULT_BLUEPRINT)}",
        "checked": {SOURCE_BRANCH: len(branch_paths), SOURCE_EVAL: len(eval_paths)},
        "offending": cast("Json", offending),
    }
    return (EXIT_LOGIC if offending else EXIT_OK), payload
