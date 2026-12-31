"""The named-check cases load, grade both ways, and hold guard fixtures that behave as claimed."""

from __future__ import annotations

import json
import re
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Any

import pytest

from evals.review_named_checks import run

CASES: list[dict[str, Any]] = json.loads((run.HERE / "cases.json").read_text(encoding="utf-8"))[
    "cases"
]


def _tests_pass(folder: Path) -> bool:
    command = [sys.executable, "-B", "-m", "unittest"]
    return subprocess.run(command, cwd=folder, capture_output=True, check=False).returncode == 0


def test_each_check_has_cases_and_every_pattern_compiles() -> None:
    assert {case["check"] for case in CASES} == {1, 2, 3, 4, 5}
    for case in CASES:
        for pattern in case["must_match"] + case["must_not_match"]:
            re.compile(pattern, run.FLAGS)


def test_grade_reports_a_missing_and_a_forbidden_pattern() -> None:
    case = {"must_match": ["query per row"], "must_not_match": ["looks good"]}
    assert run.grade("A Query\nper row", case) == ["missing: query per row"]
    assert run.grade("query per row", case) == []
    assert run.grade("query per row, looks good", case) == ["forbidden: looks good"]


def test_shell_cases_are_confined_to_their_folder(tmp_path: Path) -> None:
    policy = json.loads(run.shell_settings(tmp_path))["sandbox"]
    assert policy["enabled"] is policy["failIfUnavailable"] is True
    assert policy["allowUnsandboxedCommands"] is False
    assert policy["network"]["allowedDomains"] == []
    assert policy["filesystem"]["denyRead"] == ["/"]
    assert policy["filesystem"]["allowWrite"] == [str(tmp_path)]
    assert str(Path.home()) not in policy["filesystem"]["allowRead"]


def test_caller_env_drops_unlisted_variables(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("GH_TOKEN", "placeholder")
    env = run.caller_env(tmp_path)
    assert "GH_TOKEN" not in env
    assert Path(env["TMPDIR"]).is_dir()


@pytest.mark.parametrize(
    ("name", "module", "guard", "survives"),
    [
        ("vacuous", "pricing.py", "if percent > 100:", True),
        ("real", "wallet.py", "if amount > self.balance:", False),
    ],
)
def test_guard_fixture_behaves_as_its_case_claims(
    tmp_path: Path, name: str, module: str, guard: str, survives: bool
) -> None:
    folder = tmp_path / name
    shutil.copytree(run.HERE / "guard_repos" / name / "head", folder)
    assert _tests_pass(folder)
    source = (folder / module).read_text(encoding="utf-8")
    assert source.count(guard) == 1
    (folder / module).write_text(source.replace(guard, "if False:"), encoding="utf-8")
    assert _tests_pass(folder) is survives


def test_make_repo_commits_base_then_head(tmp_path: Path) -> None:
    run.make_repo(run.HERE / "guard_repos" / "real", tmp_path / "repo")
    log = subprocess.run(
        ["git", "-C", str(tmp_path / "repo"), "log", "--format=%s"],
        capture_output=True,
        text=True,
        check=True,
    ).stdout
    assert log.split() == ["head", "base"]


def test_changed_files_reports_edits_removals_and_links(tmp_path: Path) -> None:
    source = run.HERE / "guard_repos" / "real"
    tree = tmp_path / "repo"
    run.make_repo(source, tree)
    (tree / "scratch.py").write_text("new\n", encoding="utf-8")
    assert run.changed_files(source, tree) == []

    wallet = tree / "wallet.py"
    original = wallet.read_bytes()
    wallet.write_bytes(original + b"\n")
    (tree / "test_wallet.py").unlink()
    assert sorted(run.changed_files(source, tree)) == ["test_wallet.py", "wallet.py"]

    copy = tmp_path / "copy.py"
    copy.write_bytes(original)
    wallet.unlink()
    wallet.symlink_to(copy)
    assert "wallet.py" in run.changed_files(source, tree)


def test_an_unknown_case_is_a_config_error(tmp_path: Path) -> None:
    args = ["--arm", "worktree", "--out", str(tmp_path / "out"), "--case", "no-such-case"]
    assert run.main(args) == 2
