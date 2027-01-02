"""``git_hook_policy.py semgrep-range``: the CI entry to the scan the hook used to run.

The fake stands in for the Semgrep child only, so the real range, changed-file, and
tree-copy code runs.
"""

from __future__ import annotations

from types import SimpleNamespace
from typing import TYPE_CHECKING

import pytest

from scripts.validation import git_hook_policy as policy
from tests.ci.count_ratchet_git_harness import git_stdout as _git
from tests.lib.expectations import expect, expect_equal, expect_in

if TYPE_CHECKING:
    from pathlib import Path


def _commit(repo: Path, name: str, text: str) -> str:
    (repo / name).write_text(text, encoding="utf-8")
    _git(repo, "add", name)
    _git(repo, "commit", "-q", "-m", "test commit")
    return _git(repo, "rev-parse", "HEAD")


@pytest.fixture
def repo(tmp_path: Path) -> Path:
    root = tmp_path / "repo"
    root.mkdir()
    _git(root, "init", "-q", "-b", "work")
    _git(root, "config", "user.email", "ci-fixture@example.test")
    _git(root, "config", "user.name", "CI Fixture")
    _commit(root, "old.py", "dangerous = True\n")
    return root


@pytest.fixture
def scanned(monkeypatch: pytest.MonkeyPatch) -> list[str]:
    """Replace the Semgrep child. It reports a finding for the word ``dangerous``.

    Returns:
        The paths that the child got.
    """
    seen: list[str] = []

    def fake(tree, paths, _root, **_kwargs) -> SimpleNamespace:
        seen.extend(paths)
        found = any("dangerous" in (tree / path).read_text(encoding="utf-8") for path in paths)
        return SimpleNamespace(returncode=int(found), stdout="", stderr="")

    monkeypatch.setattr(policy, "_run_semgrep_tree", fake)
    return seen


def _scan(repo: Path, *argv: str) -> int:
    return policy.main(["--repo-root", str(repo), "semgrep-range", *argv])


@pytest.mark.parametrize(
    ("text", "status"), [("dangerous = 1\n", 1), ("safe = 1\n", 0)], ids=["finding", "clean"]
)
def test_only_the_changed_file_is_scanned(repo, scanned, text, status) -> None:
    _commit(repo, "new.py", text)

    expect_equal(_scan(repo, "--base", "HEAD^"), status)

    expect_equal(scanned, ["new.py"])


@pytest.mark.usefixtures("scanned")
def test_the_scan_reads_the_commit_and_not_the_working_tree(repo) -> None:
    _commit(repo, "new.py", "dangerous = 1\n")
    (repo / "new.py").write_text("safe = 1\n", encoding="utf-8")

    expect_equal(_scan(repo, "--base", "HEAD^"), 1)


def test_a_change_with_no_source_file_starts_no_scan(repo, scanned, capsys) -> None:
    _commit(repo, "notes.md", "dangerous\n")

    expect_equal(_scan(repo, "--base", "HEAD^"), 0)

    expect_equal(scanned, [])
    expect_in("no scan ran", capsys.readouterr().out)


@pytest.mark.parametrize(
    "argv", [("--base", "no-such-ref"), ("--base", "HEAD", "--head", "no-such-ref")]
)
def test_an_unknown_revision_is_a_config_error(repo, scanned, capsys, argv) -> None:
    expect_equal(_scan(repo, *argv), 2)

    expect_in("could not resolve", capsys.readouterr().err)
    expect_equal(scanned, [])


def test_a_shallow_clone_is_refused(repo, scanned, tmp_path) -> None:
    _commit(repo, "new.py", "safe = 1\n")
    shallow = tmp_path / "shallow"
    _git(tmp_path, "clone", "-q", "--depth=1", repo.as_uri(), str(shallow))

    status = _scan(shallow, "--base", "HEAD")
    expect(status != 0, "a shallow clone passed")

    expect_equal(scanned, [])


@pytest.mark.parametrize("spent", [0, 1], ids=["inside", "past"])
def test_the_scan_stops_at_its_own_deadline(repo, scanned, monkeypatch, capsys, spent) -> None:
    """The range scan has a shorter budget than a push, and its message names it."""
    _commit(repo, "new.py", "safe = 1\n")
    clock = iter([0.0])
    late = policy.SEMGREP_RANGE_TIMEOUT_SECONDS - 1 + spent
    monkeypatch.setattr(policy.time, "monotonic", lambda: next(clock, late))

    expect_equal(_scan(repo, "--base", "HEAD^"), spent)

    expect_equal(scanned, [] if spent else ["new.py"])
    if spent:
        expect_in(
            f"exceeded its {policy.SEMGREP_RANGE_TIMEOUT_SECONDS}s budget",
            capsys.readouterr().err,
        )
