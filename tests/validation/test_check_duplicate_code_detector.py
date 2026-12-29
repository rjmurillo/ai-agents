"""check_duplicate_code.py against the real detector and a version 1 fork point."""

from __future__ import annotations

import json
import shlex
import shutil
import sys
from typing import TYPE_CHECKING

import pytest

from tests.validation.test_check_duplicate_code import (
    REPO_ROOT,
    _commit_base,
    _fake_jscpd,
    _git,
    _repo,
    _use_runner,
)

# The import above puts this module's directory on sys.path, so it goes first.
import check_duplicate_code as gate  # isort: skip

if TYPE_CHECKING:
    from pathlib import Path


BASELINE = ".jscpd-baseline.json"
BLOCK = "".join(f"def f{i}(a, b):\n    return a * {i} + b - {i}\n\n" for i in range(12))
EXTERNAL_ERROR = 3


def _real_runner() -> list[str]:
    """The locked jscpd command, or a clean skip when 'npm ci' has not run.

    Returns:
        The command that starts the locked detector.
    """
    try:
        return gate.resolve_runner(REPO_ROOT)
    except gate.GateError:
        pytest.skip("locked jscpd is not installed (run 'npm ci --ignore-scripts')")


def test_deleted_recorded_clone_is_stale_and_prune_clears_it(tmp_path, monkeypatch) -> None:
    """--update-baseline rewrites to current clones only, so a removed clone is stale."""
    _use_runner(monkeypatch, _real_runner())
    repo = tmp_path / "repo"
    (repo / "scripts").mkdir(parents=True)
    shutil.copy(REPO_ROOT / ".jscpd.json", repo / ".jscpd.json")
    for name in ("first.py", "second.py"):
        (repo / "scripts" / name).write_text(BLOCK, encoding="utf-8")
    (repo / "scripts" / "other.py").write_text("print('x')\n" * 3, encoding="utf-8")
    assert gate.main([str(repo), "--init"]) == 0
    assert gate.main([str(repo)]) == 0
    (repo / "scripts" / "second.py").unlink()
    assert gate.main([str(repo)]) == 1
    assert gate.main([str(repo), "--prune"]) == 0
    assert gate.main([str(repo)]) == 0


def test_injected_copy_is_caught_and_ignored_mirror_is_not(tmp_path, monkeypatch) -> None:
    _use_runner(monkeypatch, _real_runner())
    repo = tmp_path / "repo"
    (repo / "scripts").mkdir(parents=True)
    (repo / "src" / "codex").mkdir(parents=True)
    shutil.copy(REPO_ROOT / ".jscpd.json", repo / ".jscpd.json")
    (repo / "scripts" / "metrics_writer.py").write_text(BLOCK, encoding="utf-8")
    (repo / "src" / "codex" / "mirror.py").write_text(BLOCK, encoding="utf-8")
    bundled = repo / "src" / "claude" / "skills" / "spec" / "scripts"
    bundled.mkdir(parents=True)
    (bundled / "metrics_writer.py").write_text(BLOCK, encoding="utf-8")
    (repo / "scripts" / "other.py").write_text("print('x')\n" * 3, encoding="utf-8")
    assert gate.main([str(repo), "--init"]) == 0
    assert gate.main([str(repo)]) == 0
    (repo / "scripts" / "copy.py").write_text(BLOCK, encoding="utf-8")
    assert gate.main([str(repo)]) == 1
    (repo / "scripts" / "copy.py").unlink()
    authored = repo / ".claude" / "lib"
    authored.mkdir(parents=True)
    (authored / "hand_written.py").write_text(BLOCK, encoding="utf-8")
    assert gate.main([str(repo)]) == 1
    (authored / "hand_written.py").unlink()
    (bundled / "authored.py").write_text(BLOCK, encoding="utf-8")
    assert gate.main([str(repo)]) == 1


@pytest.mark.parametrize(
    ("bundled", "expected"),
    [
        ("src/claude/skills/spec/scripts/metrics_writer.py", 0),
        ("src/claude/skills/spec/scripts/redact_secrets.py", 0),
        ("src/claude/skills/github/scripts/issue/redact_secrets.py", 0),
        ("src/claude/skills/github/scripts/issue/authored.py", 1),
    ],
)
def test_only_the_named_bundled_copies_are_ignored(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, bundled: str, expected: int
) -> None:
    """The copy arrives after --init, so the baseline cannot hide it."""
    _use_runner(monkeypatch, _real_runner())
    repo = tmp_path / "repo"
    (repo / "scripts").mkdir(parents=True)
    shutil.copy(REPO_ROOT / ".jscpd.json", repo / ".jscpd.json")
    (repo / "scripts" / "source.py").write_text(BLOCK, encoding="utf-8")
    (repo / "scripts" / "other.py").write_text("print('x')\n" * 3, encoding="utf-8")
    assert gate.main([str(repo), "--init"]) == 0
    copy = repo / bundled
    copy.parent.mkdir(parents=True)
    copy.write_text(BLOCK, encoding="utf-8")
    assert gate.main([str(repo)]) == expected


def _legacy(prints: dict[str, int]) -> str:
    return json.dumps({"version": 1, "fingerprints": prints})


def _expect_exit(repo: Path, code: int, *args: str) -> None:
    actual = gate.main([str(repo), *args])
    if actual != code:
        pytest.fail(f"gate {args} exited {actual}, expected {code}")


def _expect_text(text: str, *present: str, absent: str | None = None) -> None:
    missing = [part for part in present if part not in text]
    if missing or (absent and absent in text):
        pytest.fail(f"missing {missing} or unexpected {absent!r} in:\n{text}")


def _regenerate(repo: Path) -> None:
    (repo / BASELINE).unlink()
    _expect_exit(repo, 0, "--init")


def _add_clone(repo: Path) -> None:
    block = BLOCK.replace("*", "-").replace("def f", "def g")
    for name in ("third.py", "fourth.py"):
        (repo / "scripts" / name).write_text(block, encoding="utf-8")


@pytest.fixture
def migrated(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """Fork point: one real clone and a version 1 baseline. Tree: the migrated baseline.

    Returns:
        The repository root.
    """
    _use_runner(monkeypatch, _real_runner())
    repo = tmp_path / "repo"
    (repo / "scripts").mkdir(parents=True)
    shutil.copy(REPO_ROOT / ".jscpd.json", repo / ".jscpd.json")
    for name in ("first.py", "second.py"):
        (repo / "scripts" / name).write_text(BLOCK, encoding="utf-8")
    (repo / BASELINE).write_text(_legacy({"old-hash": 1}), encoding="utf-8")
    _commit_base(repo)
    _regenerate(repo)
    return repo


def test_legacy_base_passes_when_nothing_grew(migrated, capsys) -> None:
    _expect_exit(migrated, 0, "--base-ref", "main")
    _expect_text(capsys.readouterr().out, "scanning that tree for the ceiling")


def test_new_clone_with_regenerated_baseline_fails(migrated, capsys) -> None:
    _add_clone(migrated)
    _regenerate(migrated)
    _expect_exit(migrated, 0)
    capsys.readouterr()
    _expect_exit(migrated, 1, "--base-ref", "main")
    output = capsys.readouterr().out
    _expect_text(output, "The baseline may not grow", "third.py", absent="first.py")


def test_prune_on_a_legacy_base_only_shrinks(migrated) -> None:
    before = (migrated / BASELINE).read_text(encoding="utf-8")
    _add_clone(migrated)
    _expect_exit(migrated, 1, "--base-ref", "main", "--prune")
    if (migrated / BASELINE).read_text(encoding="utf-8") != before:
        pytest.fail("a refused --prune changed the baseline")
    for name in ("second.py", "third.py", "fourth.py"):
        (migrated / "scripts" / name).unlink()
    _expect_exit(migrated, 0, "--base-ref", "main", "--prune")
    saved = (migrated / BASELINE).read_text(encoding="utf-8")
    if saved != gate.render_baseline({}):
        pytest.fail(f"--prune kept entries: {saved}")


def test_branch_config_cannot_change_the_ceiling(migrated, capsys) -> None:
    """The fork point's own config decides what its tree holds."""
    config = json.loads((migrated / ".jscpd.json").read_text(encoding="utf-8"))
    config["ignore"] = []
    (migrated / ".jscpd.json").write_text(json.dumps(config), encoding="utf-8")
    mirror = migrated / "src" / "codex"
    mirror.mkdir(parents=True)
    (mirror / "mirror.py").write_text(BLOCK, encoding="utf-8")
    _regenerate(migrated)
    capsys.readouterr()
    _expect_exit(migrated, 1, "--base-ref", "main")
    _expect_text(capsys.readouterr().out, "Ceiling: 1 clone(s) in that tree")


@pytest.mark.parametrize(
    "case",
    [
        (_legacy({}), 1, 2, "holds 1 clones but its baseline allows 0"),
        (_legacy({"old-1": 1, "old-2": 1}), 2, 0, "Ceiling: 2 clone(s) in that tree"),
        # Three copies of one fingerprint exceed an allowance of two entries.
        (_legacy({"old-1": 1, "old-2": 1}), 3, 2, "holds 3 clones but its baseline allows 2"),
        (_legacy({"old-hash": 0}), 1, 2, "must map strings to positive integers"),
        ('{"version": 3, "fingerprints": {}}', 1, 2, "integer version 2, found 3"),
        ('{"version": true, "fingerprints": {}}', 1, 2, "integer version 2, found true"),
        ("[]", 1, 2, "integer version 2, found null"),
        ("not json", 1, 2, "invalid JSON"),
    ],
)
def test_legacy_base_limits_with_a_fake_detector(case, tmp_path, monkeypatch, capsys) -> None:
    """These need no real detection, so they never skip."""
    base_text, found, code, message = case
    repo = _repo(tmp_path, {"a": found})
    (repo / BASELINE).write_text(base_text, encoding="utf-8")
    _commit_base(repo)
    (repo / BASELINE).write_text(gate.render_baseline({"a": found}), encoding="utf-8")
    _use_runner(monkeypatch, shlex.split(_fake_jscpd(tmp_path, {"a": found})))
    _expect_exit(repo, code, "--base-ref", "main")
    captured = capsys.readouterr()
    _expect_text(captured.out + captured.err, message)


@pytest.mark.parametrize(
    ("commit", "message"),
    [
        ("HEAD", r"scan of the tree at HEAD: jscpd exited 7"),
        ("0" * 40, r"cannot check out the tree at 0{12} \(exit \d+\): \S"),
    ],
)
def test_scan_commit_names_the_failed_step(commit, message, tmp_path) -> None:
    repo = _repo(tmp_path, {})
    _commit_base(repo)
    with pytest.raises(gate.GateError, match=message) as caught:
        gate.scan_commit(repo, [sys.executable, "-c", "raise SystemExit(7)"], commit)
    if caught.value.code != EXTERNAL_ERROR:
        pytest.fail(f"exit code {caught.value.code}")


def test_failed_clone_of_a_non_repository_is_an_external_error(tmp_path) -> None:
    with pytest.raises(gate.GateError, match="cannot check out the tree") as caught:
        gate.scan_commit(_repo(tmp_path, {}), ["unused"], "HEAD")
    if caught.value.code != EXTERNAL_ERROR:
        pytest.fail(f"exit code {caught.value.code}")


def test_missing_fork_point_baseline_is_reported(tmp_path, monkeypatch, capsys) -> None:
    repo = _repo(tmp_path, {"a": 1})
    baseline = (repo / BASELINE).read_text(encoding="utf-8")
    (repo / BASELINE).unlink()
    _commit_base(repo)
    (repo / BASELINE).write_text(baseline, encoding="utf-8")
    _use_runner(monkeypatch, shlex.split(_fake_jscpd(tmp_path, {"a": 1})))
    _expect_exit(repo, 0, "--base-ref", "main")
    _expect_text(capsys.readouterr().out, "the ceiling has no base cap")


def test_unreadable_fork_point_tree_never_drops_the_cap(tmp_path, monkeypatch, capsys) -> None:
    """A git fault must not read as "no baseline there"."""
    repo = _repo(tmp_path, {"a": 1})
    _commit_base(repo)
    _use_runner(monkeypatch, shlex.split(_fake_jscpd(tmp_path, {"a": 1})))
    tree = _git(repo, "rev-parse", "HEAD^{tree}")
    (repo / ".git" / "objects" / tree[:2] / tree[2:]).unlink()
    _expect_exit(repo, EXTERNAL_ERROR, "--base-ref", "main")
    _expect_text(capsys.readouterr().err, "git cannot list the tree")
