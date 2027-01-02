"""Tests for scripts/validation/secret_scan.py.

The stub tests pin the command line and the exit codes. The real-binary tests prove
that gitleaks finds a secret through that command line. They build the secret at run
time, so this file holds none.
"""

from __future__ import annotations

import json
import shutil
from typing import TYPE_CHECKING

import pytest

from scripts.validation import secret_scan
from tests.ci.count_ratchet_git_harness import git
from tests.ci.count_ratchet_git_harness import git_stdout as _git
from tests.lib.expectations import expect, expect_equal, expect_in, expect_not_in

if TYPE_CHECKING:
    from pathlib import Path

needs_gitleaks = pytest.mark.skipif(
    shutil.which("gitleaks") is None, reason="gitleaks is not installed"
)


def _commit(repo: Path, text: str) -> str:
    (repo / "config.py").write_text(text, encoding="utf-8")
    _git(repo, "add", "-A")
    _git(repo, "commit", "-q", "-m", "test commit")
    return _git(repo, "rev-parse", "HEAD")


@pytest.fixture
def repo(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    root = tmp_path / "repo"
    root.mkdir()
    _git(root, "init", "-q", "-b", "work")
    _git(root, "config", "user.email", "ci-fixture@example.test")
    _git(root, "config", "user.name", "CI Fixture")
    _commit(root, "SAFE = 1\n")
    monkeypatch.delenv("CI", raising=False)
    return root


@pytest.fixture
def stub(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """Put a fake gitleaks first on PATH. It logs its arguments and exits STUB_STATUS.

    Returns:
        The log of the arguments.
    """
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    log = tmp_path / "argv.json"
    binary = bin_dir / "gitleaks"
    binary.write_text(
        "#!/usr/bin/env python3\n"
        "import json, os, sys\n"
        f"json.dump(sys.argv[1:], open({str(log)!r}, 'w'))\n"
        "sys.exit(int(os.environ.get('STUB_STATUS', '0')))\n",
        encoding="utf-8",
    )
    binary.chmod(0o755)
    monkeypatch.setenv("PATH", str(bin_dir), prepend=":")
    return log


def _scan(repo: Path, *argv: str) -> int:
    return secret_scan.main([*argv, "--repo-root", str(repo)])


def test_the_staged_scan_redacts_and_does_not_read_history(repo, stub) -> None:
    expect_equal(_scan(repo, "--staged"), 0)

    argv = json.loads(stub.read_text(encoding="utf-8"))
    expect_equal(argv[:2], ["git", "--staged"])
    expect_in("--redact", " ".join(argv))
    expect_not_in("--log-opts", " ".join(argv))


def test_the_range_scan_passes_commit_ids_and_not_the_given_names(repo, stub) -> None:
    base = _git(repo, "rev-parse", "HEAD")
    head = _commit(repo, "SAFE = 2\n")

    expect_equal(_scan(repo, "--base", "HEAD^", "--head", "work"), 0)

    argv = json.loads(stub.read_text(encoding="utf-8"))
    expect_equal(argv[1], "--log-opts")
    expect_equal(argv[2].split()[-1], f"{base}..{head}")


@pytest.mark.parametrize(
    ("status", "outcome"),
    [
        (secret_scan.LEAK_STATUS, (1, "found a secret")),
        (1, (3, "The scan is incomplete")),
        (126, (3, "The scan is incomplete")),
    ],
)
@pytest.mark.usefixtures("stub")
def test_a_leak_and_a_broken_scan_have_different_codes(
    repo, monkeypatch, capsys, status, outcome
) -> None:
    expected, message = outcome
    monkeypatch.setenv("STUB_STATUS", str(status))

    expect_equal(_scan(repo, "--staged"), expected)

    expect_in(message, capsys.readouterr().err)


@pytest.mark.parametrize("revision", ["no-such-revision", "--all"])
def test_a_base_that_is_not_a_commit_is_refused(repo, stub, capsys, revision) -> None:
    expect_equal(_scan(repo, f"--base={revision}"), 2)

    expect_in("cannot resolve the range", capsys.readouterr().err)
    expect(not stub.exists(), "a scan ran")


def _merge_side_branches(repo: Path, count: int) -> str:
    """Merge ``count`` side branches into the current one in one commit.

    Returns:
        The commit that the branches start from.
    """
    base = _git(repo, "rev-parse", "HEAD")
    sides = [f"side-{number}" for number in range(count)]
    for side in sides:
        _git(repo, "checkout", "-q", "-b", side, base)
        (repo / side).write_text("side\n", encoding="utf-8")
        _git(repo, "add", "-A")
        _git(repo, "commit", "-q", "-m", side)
    _git(repo, "checkout", "-q", "work")
    _commit(repo, "work = 1\n")
    _git(repo, "merge", "-q", "--no-edit", *sides)
    return base


def test_a_merge_of_more_than_two_parents_is_refused(repo, stub, capsys) -> None:
    base = _merge_side_branches(repo, 2)

    expect_equal(_scan(repo, "--base", base), secret_scan.EXIT_CONFIG)

    expect_in(_git(repo, "rev-parse", "HEAD"), capsys.readouterr().err)
    expect(not stub.exists(), "a scan ran")


def test_a_merge_of_two_parents_is_scanned(repo, stub) -> None:
    base = _merge_side_branches(repo, 1)

    expect_equal(_scan(repo, "--base", base), secret_scan.EXIT_SUCCESS)

    expect(stub.exists(), "no scan ran")


def test_a_failed_merge_listing_is_external(repo, stub, monkeypatch, capsys) -> None:
    monkeypatch.setattr(
        secret_scan,
        "_git_output",
        lambda _root, command, *_argv: None if command == "rev-list" else "a" * 40,
    )

    expect_equal(_scan(repo, "--base", "HEAD"), secret_scan.EXIT_EXTERNAL)

    expect_in("cannot list the merges", capsys.readouterr().err)
    expect(not stub.exists(), "a scan ran")


@pytest.mark.parametrize(("ci", "outcome"), [("", (0, "NOTICE")), ("true", (3, "ERROR"))])
def test_an_absent_gitleaks_passes_on_a_workstation_and_fails_in_ci(
    repo, monkeypatch, capsys, ci, outcome
) -> None:
    expected, label = outcome
    monkeypatch.setattr(secret_scan.shutil, "which", lambda _name: None)
    monkeypatch.setenv("CI", ci)

    expect_equal(_scan(repo, "--staged"), expected)

    message = capsys.readouterr().err
    expect_in(f"{label}: gitleaks is not installed", message)
    expect_in(secret_scan.INSTALL_COMMAND, message)


def test_a_scan_past_its_deadline_is_external(repo, stub, monkeypatch) -> None:
    (stub.parent / "bin" / "gitleaks").write_text("#!/bin/sh\nexec sleep 30\n", encoding="utf-8")
    monkeypatch.setattr(secret_scan, "SCAN_TIMEOUT_SECONDS", 0.5)

    expect_equal(_scan(repo, "--staged"), 3)


def _secret() -> str:
    return "ghp_" + "".join(
        chr(ord("a") + (index * 7) % 26) + str(index % 10) for index in range(18)
    )


@needs_gitleaks
def test_real_gitleaks_blocks_a_staged_secret_and_does_not_print_it(repo, capfd) -> None:
    secret = _secret()
    (repo / "config.py").write_text(f'TOKEN = "{secret}"\n', encoding="utf-8")
    _git(repo, "add", "-A")

    expect_equal(_scan(repo, "--staged"), 1)

    output = "".join(capfd.readouterr())
    expect_in("config.py", output)
    expect_not_in(secret, output)


@needs_gitleaks
def test_real_gitleaks_finds_a_secret_that_a_later_commit_removed(repo, capfd) -> None:
    _commit(repo, f'TOKEN = "{_secret()}"\n')
    _commit(repo, "SAFE = 3\n")

    expect_equal(_scan(repo, "--base", "HEAD~2"), 1)
    expect_in("Fingerprint", "".join(capfd.readouterr()))
    expect_equal(_scan(repo, "--base", "HEAD"), 0)


@needs_gitleaks
@pytest.mark.parametrize("conflict", [True, False])
def test_real_gitleaks_finds_a_secret_that_only_the_merge_commit_adds(
    repo, capfd, conflict
) -> None:
    base = _commit(repo, "start = 1\n")
    _git(repo, "checkout", "-q", "-b", "side")
    _commit(repo, "side = 1\n")
    _git(repo, "checkout", "-q", "work")
    if conflict:
        _commit(repo, "main = 1\n")
    git(repo, "merge", "--no-commit", "--no-ff", "side")
    _commit(repo, f'TOKEN = "{_secret()}"\n')
    expect_equal(len(_git(repo, "rev-list", "--parents", "-1", "HEAD").split()), 3)

    expect_equal(_scan(repo, "--base", base), secret_scan.EXIT_FOUND)

    expect_not_in(_secret(), capfd.readouterr().out)


@needs_gitleaks
@pytest.mark.parametrize("attribute", ["-diff", "binary"])
def test_real_gitleaks_reads_a_file_whose_attribute_hides_its_patch(repo, attribute) -> None:
    base = _git(repo, "rev-parse", "HEAD")
    (repo / ".gitattributes").write_text(f"config.py {attribute}\n", encoding="utf-8")
    _commit(repo, f'TOKEN = "{_secret()}"\n')

    expect_equal(_scan(repo, "--base", base), secret_scan.EXIT_FOUND)


@needs_gitleaks
def test_real_gitleaks_honors_the_reviewed_exception(repo) -> None:
    (repo / "config.py").write_text(f'TOKEN = "{_secret()}"  # gitleaks:allow\n', encoding="utf-8")
    _git(repo, "add", "-A")

    expect_equal(_scan(repo, "--staged"), 0)
