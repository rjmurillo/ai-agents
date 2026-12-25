"""Shared pieces for the tests of the one-shot cases (issue #8331).

A small repository plays one pull request: a base, a reviewed commit with a
defect, and the fix commit with two hidden tests.
"""

from __future__ import annotations

import os
import sys
from pathlib import Path
from typing import TYPE_CHECKING

from scripts.oneshot_cases import build, grade, sandbox
from scripts.oneshot_cases.plan import Candidate

if TYPE_CHECKING:
    from collections.abc import Mapping, Sequence

    from scripts.oneshot_cases.rules import Record

SOURCE = "scripts/tool.py"
COPY = "src/copy/scripts/tool.py"
TESTS = "tests/test_tool.py"
DEFECT = "def halve(value):\n    return value / 2\n"
FIXED = "def halve(value):\n    return value / 2 if value else 0\n"
HEAD = "import sys\nsys.path.insert(0, 'scripts')\nfrom tool import halve\n\n\n"
SEEN = HEAD + "def test_even():\n    assert halve(4) == 2\n"
ONE_HIDDEN = SEEN + "\n\ndef test_none():\n    assert halve(None) == 0\n"
HIDDEN = ONE_HIDDEN + "\n\ndef test_empty():\n    assert halve('') == 0\n"
WHO = ("-c", "user.name=t", "-c", "user.email=t@example.invalid", "-c", "commit.gpgsign=false")


def make_repo(tmp_path: Path) -> Path:
    """
    Returns:
        A new empty repository.
    """
    root = tmp_path / "repo"
    root.mkdir()
    sandbox.git(root, "init", "-q")
    return root


def commit(repo: Path, files: Mapping[str, str | None], message: str) -> str:
    """A path without text is deleted.

    Returns:
        The id of the new commit.
    """
    for name, text in files.items():
        target = repo / name
        if text is None:
            target.unlink()
            continue
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(text, encoding="utf-8")
    sandbox.git(repo, "add", "-A")
    sandbox.git(repo, *WHO, "commit", "-q", "--no-verify", "-m", message)
    return sandbox.git(repo, "rev-parse", "HEAD").strip()


def pull_request(
    repo: Path,
    *,
    base: Mapping[str, str] | None = None,
    told: str = "feat: halve a value",
    tests: str = HIDDEN,
) -> Candidate:
    """
    Returns:
        The case of a pull request whose fix brought the hidden tests.
    """
    first = commit(repo, base or {"README.md": "a tool\n"}, "base")
    reviewed = commit(repo, {SOURCE: DEFECT, COPY: DEFECT, TESTS: SEEN}, told)
    fix = commit(repo, {SOURCE: FIXED, COPY: FIXED, TESTS: tests}, "fix: empty values")
    return Candidate(7400, reviewed, first, fix, ("R1",), ("edge-case",))


def run_plain(
    _venv: Path, tree: Path, out: Path, files: Sequence[str], _git_dir: Path
) -> dict[str, str]:
    """Stand in for ``grade.run_tests`` without bubblewrap, which CI does not have.

    Returns:
        The outcomes of the test files.
    """
    out.mkdir(parents=True)
    command = [sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider", "-o", "addopts="]
    command += ["-p", "no:testmon", f"--junitxml={out}/junit.xml", *files]
    sandbox.run_process(command, tree, os.environ, timeout=60)
    return grade.read_junit(out / "junit.xml")


def built(repo: Path, case: Candidate, tmp_path: Path) -> Record:
    """
    Returns:
        The corpus row of a case.
    """
    return build.build_case(repo, Path(sys.prefix), case, tmp_path / "scratch")
