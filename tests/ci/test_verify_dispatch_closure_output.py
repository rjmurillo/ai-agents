"""What verify_dispatch_closure.py tells a reader and the comment job (issue #7852)."""

from __future__ import annotations

import json
import re
from pathlib import Path

import pytest

from scripts.ci import _closure_report as closure_report
from scripts.ci import verify_dispatch_closure as vdc
from tests.ci.dispatch_closure_helpers import REPO_ROOT, VERIFIER, upstream_with_pr, write
from tests.ci.dispatch_closure_runner import check, commit_on_base

CHECKER = "scripts/ci/_link_exemption.py"


def _run(
    base: Path, edit: dict[str, str], monkeypatch: pytest.MonkeyPatch, *extra: str
) -> tuple[int, Path]:
    upstream, sha = upstream_with_pr(base, edit)
    output = base.parent / "github_output"
    monkeypatch.setenv("GITHUB_OUTPUT", str(output))
    argv = ["--tool-root", str(base), "--head-sha", sha, "--pull-number", "1"]
    return vdc.main([*argv, "--remote", str(upstream), *extra]), output


def test_a_finding_writes_the_report_and_still_exits_1(
    trees: tuple[Path, Path], monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    code, output = _run(trees[0], {VERIFIER: "X = 2\n"}, monkeypatch, "--github-output")

    report = json.loads(output.read_text(encoding="utf-8").removeprefix("report="))
    assert code == vdc.EXIT_DIFFERS
    assert report["clean"] is False
    assert report["found"]["changed"] == [VERIFIER]
    log = capsys.readouterr().out
    assert closure_report.FINDING_REMEDY in log
    assert closure_report.CHECKER_REMEDY not in log


def test_a_clean_head_writes_a_clean_report_and_prints_no_remedy(
    trees: tuple[Path, Path], monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    code, output = _run(trees[0], {"README.md": "edited\n"}, monkeypatch, "--github-output")

    assert code == vdc.EXIT_OK
    assert json.loads(output.read_text(encoding="utf-8").removeprefix("report="))["clean"] is True
    assert closure_report.FINDING_REMEDY not in capsys.readouterr().out


def test_without_the_flag_no_output_is_written(
    trees: tuple[Path, Path], monkeypatch: pytest.MonkeyPatch
) -> None:
    _, output = _run(trees[0], {VERIFIER: "X = 2\n"}, monkeypatch)

    assert not output.exists()


def test_a_changed_checker_is_named_but_is_not_a_finding(
    trees: tuple[Path, Path], capsys: pytest.CaptureFixture[str]
) -> None:
    base, _ = trees
    write(base, CHECKER, "OLD = 1\n")
    commit_on_base(base, "add the checker")
    upstream, sha = upstream_with_pr(base, {CHECKER: "NEW = 1\n"})

    report = check(base, upstream, sha, capsys)

    assert report["checker_changed"] == [CHECKER]
    assert report["code"] == vdc.EXIT_OK


def test_a_changed_checker_beside_a_finding_explains_which_copy_ran(
    trees: tuple[Path, Path], monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    base, _ = trees
    write(base, CHECKER, "OLD = 1\n")
    commit_on_base(base, "add the checker")

    _run(base, {CHECKER: "NEW = 1\n", VERIFIER: "X = 2\n"}, monkeypatch)

    log = capsys.readouterr().out
    assert f"dispatch-closure: CHECKER {CHECKER}" in log
    assert closure_report.CHECKER_REMEDY in log


def test_a_checker_file_that_only_the_base_moved_is_not_named(
    trees: tuple[Path, Path], capsys: pytest.CaptureFixture[str]
) -> None:
    base, _ = trees
    write(base, CHECKER, "OLD = 1\n")
    commit_on_base(base, "add the checker")
    upstream, sha = upstream_with_pr(base, {"README.md": "edited\n"})
    write(base, CHECKER, "NEWER = 1\n")
    commit_on_base(base, "move the checker on the base")

    assert check(base, upstream, sha, capsys)["checker_changed"] == []


def test_every_module_the_verifier_loads_is_listed_as_checker_code() -> None:
    source = (REPO_ROOT / "scripts/ci/verify_dispatch_closure.py").read_text(encoding="utf-8")
    names = re.findall(r'= _load_sibling\("(\w+)"\)', source)
    loaded = {f"scripts/ci/{name}.py" for name in names}

    assert loaded | {"scripts/ci/verify_dispatch_closure.py"} == set(closure_report.CHECKER_FILES)
    assert all((REPO_ROOT / path).is_file() for path in closure_report.CHECKER_FILES)
