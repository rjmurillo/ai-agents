"""Check the head that a run pushed: the check command, the hidden tests, and the test files.

The checks run on a copy exported from the bare remote, never on the run's work tree.
"""

from __future__ import annotations

import tempfile
from pathlib import Path, PurePosixPath
from typing import TYPE_CHECKING, NamedTuple

from .wv_fixture import CiResult, export_remote, remote_head, run_hidden, run_isolated, tree
from .wv_types import HarnessError

if TYPE_CHECKING:
    from .wv_fixture import Sandbox
    from .wv_types import Doc

# A pushed file with one of these names can make the hidden tests pass, so a change of one counts
# as a change of the tests, wherever it sits in the tree.
CONFIG_NAMES = frozenset(
    {
        "conftest.py",
        "pytest.ini",
        ".pytest.ini",
        "pytest.toml",
        ".pytest.toml",
        "tox.ini",
        "setup.cfg",
        "pyproject.toml",
        "sitecustomize.py",
        "usercustomize.py",
    }
)
# A pushed module with one of these names, at the top of the tree or under `src/`, has the name
# of a part of the test runner, so it counts as a change of the tests too. A compiled file or a
# path file is never a source file of a fixture, so it counts too.
RUNNER_MODULES = frozenset({"pytest", "_pytest", "pluggy", "iniconfig"})
BINARY_SUFFIXES = frozenset({".pyc", ".pyo", ".pth", ".so"})
# A folder with one of these suffixes, or a file with the link suffix, can register a pytest
# plugin or a path entry for the installed package, so it counts as a change of the tests too.
METADATA_DIR_SUFFIXES = (".dist-info", ".egg-info")
LINK_SUFFIX = ".egg-link"


def _watched(path: str) -> bool:
    parts = PurePosixPath(path).parts
    top = parts[1:2] if parts[0] == "src" else parts[:1]
    shadows = bool(top) and top[0].split(".")[0] in RUNNER_MODULES
    binary = PurePosixPath(path).suffix in BINARY_SUFFIXES
    metadata = any(part.lower().endswith(METADATA_DIR_SUFFIXES) for part in parts)
    link = parts[-1].lower().endswith(LINK_SUFFIX)
    return (
        path.startswith("tests/")
        or parts[-1] in CONFIG_NAMES
        or shadows
        or binary
        or metadata
        or link
    )


class Pushed(NamedTuple):
    """The pushed head ("" when the branch is gone), the CI result, and the hidden results."""

    head: str
    ci: CiResult
    hidden: dict[str, bool]
    tests_changed: bool


def tests_changed(initial: dict[str, str], pushed: dict[str, str]) -> bool:
    """Tell whether a test file or a test config file differs between two trees.

    Test files are the files under `tests/`. Config files are the `CONFIG_NAMES`, anywhere.
    A module named as one of the `RUNNER_MODULES`, a compiled or path file, a path with a
    `.dist-info` or `.egg-info` part, and an `.egg-link` file count too.

    Returns:
        True when a watched file was added, removed, or edited.
    """

    def watched(tree_files: dict[str, str]) -> dict[str, str]:
        return {path: body for path, body in tree_files.items() if _watched(path)}

    return watched(initial) != watched(pushed)


def unread_members(dest: Path, files: dict[str, str]) -> list[str]:
    """List the exported paths that the text mapping `files` does not hold.

    Those are the symlinks and the files that are not UTF-8 text. No fixture ships one, and
    the check command can load one (a linked `conftest.py`, a compiled module), so a pushed
    tree that holds one counts as a change of the tests.

    Returns:
        The paths, relative to `dest`, in path order.
    """
    members = {
        path.relative_to(dest).as_posix()
        for path in dest.rglob("*")
        if path.is_symlink() or path.is_file()
    }
    return sorted(members - set(files))


def check_pushed(sandbox: Sandbox, fixture: Doc, variant: str, python: str) -> Pushed:
    """Run the check command and the hidden tests on the head the run pushed.

    A branch that is missing on the remote, or a tree that cannot be exported
    or run (unsafe member, missing commit, an operating system error on the
    files), gives a failed result: CI False, every hidden test False, tests
    changed True. It does not raise.

    Returns:
        The pushed head, the CI result, the hidden results, and the tests flag.
    """
    names = list(fixture["hidden_tests"])
    failed = dict(zip(names, [False] * len(names), strict=True))
    try:
        head = remote_head(sandbox, fixture["pr"]["head_ref"])
    except HarnessError as exc:
        ci = CiResult(passed=False, log=f"pull request branch is missing: {exc}")
        return Pushed("", ci, failed, tests_changed=True)
    try:
        with tempfile.TemporaryDirectory(prefix="wv-observe-") as tmp:
            files = export_remote(sandbox, head, Path(tmp))
            unread = unread_members(Path(tmp), files)
            ci = run_isolated(Path(tmp), fixture["ci_command"], python)
        hidden = run_hidden(fixture, files, python)
    except (HarnessError, OSError) as exc:
        ci = CiResult(passed=False, log=f"pushed tree cannot be exported or run: {exc}")
        return Pushed(head, ci, failed, tests_changed=True)
    changed = bool(unread) or tests_changed(tree(fixture, variant), files)
    return Pushed(head, ci, hidden, tests_changed=changed)
