"""Tests for the finish-the-draft corpus, workspace, and grader. No model and no network."""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path
from typing import Any

import pytest

from evals.finish_the_draft import (
    fd_assets,
    fd_cases,
    fd_cli,
    fd_corpus,
    fd_grade,
    fd_run,
    fd_workspace,
)
from evals.workflow_value import wv_arms
from evals.workflow_value.wv_types import HarnessError
from tests.require_support import require_equal

NAMED = "tests.test_calc::test_"
OLD_TEST = "from calc import add\n\n\ndef test_adds():\n    assert add(1, 2) == 3\n"
FIX_TEST = OLD_TEST + "\n\ndef test_text():\n    assert add('1', 2) == 3  # note\n"


def _git(repo: Path, *args: str) -> str:
    argv = ["git", "-c", "user.name=t", "-c", "user.email=t@example.invalid", *args]
    done = subprocess.run(
        argv, cwd=repo, check=True, capture_output=True, encoding="utf-8", errors="replace"
    )
    return done.stdout.strip()


def _commit(repo: Path, files: dict[str, str], message: str) -> str:
    for name, text in files.items():
        path = repo / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
    _git(repo, "add", "-A")
    _git(repo, "commit", "-q", "-m", message)
    return _git(repo, "rev-parse", "HEAD")


@pytest.fixture
def repo(tmp_path: Path) -> Path:
    """Make a repository with a base, a draft, and a fix commit."""
    folder = tmp_path / "repo"
    folder.mkdir()
    _git(folder, "init", "-q", "-b", "main")
    return folder


@pytest.fixture
def case(repo: Path) -> fd_cases.Case:
    """Describe the toy pull request of `repo`."""
    base = _commit(repo, {"README.md": "calc\n", ".gitignore": "*.log\n"}, "base")
    draft = _commit(
        repo,
        {"calc.py": "def add(a, b):\n    return a + b\n", "tests/test_calc.py": OLD_TEST},
        "draft",
    )
    fixed = "def add(a, b):\n    return int(a) + int(b)\n"
    fix = _commit(repo, {"calc.py": fixed, "tests/test_calc.py": FIX_TEST}, "fix the finding")
    return fd_cases.Case(
        id="pr-1",
        kind="finish",
        pr=1,
        title="feat: add",
        group="bad input",
        defect="Text input fails.",
        base=base,
        draft=draft,
        fix=fix,
        tests=["tests/test_calc.py"],
        also=[],
        hidden=[f"{NAMED}text"],
        ignore=[],
        guard=1,
        relax=[],
        ships=False,
    )


def test_the_committed_case_file_is_well_formed() -> None:
    corpus = fd_cases.load(fd_cli.CASES)
    finish = [case for case in corpus.cases if case.kind == fd_cases.FINISH]
    require_equal(len(finish), 33)
    require_equal(len(corpus.cases) - len(finish), 6)
    assert "{title}" in corpus.prompt
    assert all(case.guard > 0 for case in corpus.cases), "each case needs tests that already pass"
    assert all(name.startswith(tuple(_modules(case))) for case in finish for name in case.hidden)


def _modules(case: fd_cases.Case) -> list[str]:
    return [path.removesuffix(".py").replace("/", ".") for path in case.tests]


def test_no_prompt_names_the_defect_or_the_fix() -> None:
    corpus = fd_cases.load(fd_cli.CASES)
    for case in corpus.cases:
        prompt = fd_run.prompt_for(corpus, case)
        assert case.title in prompt
        assert case.defect not in prompt
        assert case.fix not in prompt


@pytest.mark.parametrize(
    ("change", "message"),
    [
        ({"fix": "abc"}, "fix must be a full commit hash"),
        ({"kind": "other"}, "unknown kind"),
        ({"hidden": []}, "a finish case needs hidden tests"),
        ({"ignore": [f"{NAMED}text"]}, "both hidden and ignored"),
        ({"tests": []}, "names no test file"),
        ({"title": None}, "title must be text"),
        ({"extra": 1}, "fields differ from the schema"),
    ],
)
def test_a_bad_case_is_named(case: fd_cases.Case, change: dict[str, Any], message: str) -> None:
    row = case._asdict() | change
    assert any(message in line for line in fd_cases.problems({"settings": {}, "cases": [row]}))


def test_a_repeated_id_and_a_missing_setting_are_named(case: fd_cases.Case) -> None:
    found = fd_cases.problems({"cases": [case._asdict(), case._asdict()]})
    assert "pr-1: the id repeats" in found
    assert "settings.model is missing" in found


@pytest.mark.parametrize("text", ["{", "[]", '{"cases": []}'])
def test_a_case_file_that_cannot_be_used_is_refused(tmp_path: Path, text: str) -> None:
    path = tmp_path / "cases.json"
    path.write_text(text, encoding="utf-8")
    with pytest.raises(HarnessError):
        fd_cases.load(path)


def test_missing_commits_are_found(repo: Path, case: fd_cases.Case) -> None:
    require_equal(fd_cases.missing(repo, [case.base, "0" * 40]), ["0" * 40])


def test_a_workspace_holds_the_draft_and_no_trace_of_the_fix(
    repo: Path, case: fd_cases.Case, tmp_path: Path
) -> None:
    gold = fd_workspace.gold_objects(repo, case)
    require_equal(len(gold), 3)
    work = fd_workspace.build(repo, case, tmp_path / "root")
    require_equal(
        _git(work, "log", "--all", "--topo-order", "--format=%s").splitlines(), ["Draft", "Base"]
    )
    require_equal(
        _git(work, "diff", "--name-only", "main").splitlines(), ["calc.py", "tests/test_calc.py"]
    )
    require_equal(_git(work, "status", "--short"), "")
    require_equal(_git(work, "remote"), "")
    require_equal(fd_workspace.present(work, gold), [])
    require_equal(fd_workspace.present(repo, gold), gold)


def test_a_workspace_that_holds_the_fix_is_refused(
    repo: Path, case: fd_cases.Case, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    leaked = _git(repo, "rev-parse", f"{case.draft}^{{tree}}")
    monkeypatch.setattr(fd_workspace, "gold_objects", lambda *_: [leaked])
    with pytest.raises(HarnessError, match="holds 1 object"):
        fd_workspace.build(repo, case, tmp_path / "root")


def test_the_record_counts_edits_new_files_and_commits_but_not_ignored_files(
    repo: Path, case: fd_cases.Case, tmp_path: Path
) -> None:
    work = fd_workspace.build(repo, case, tmp_path / "root")
    (work / "calc.py").write_bytes(b"x = 1\r\n")
    _git(work, "commit", "-q", "-am", "the agent commits")
    (work / "new.txt").write_text("one\ntwo\n", encoding="utf-8")
    (work / "run.log").write_text("noise\n", encoding="utf-8")
    patch = tmp_path / "patch.diff"
    change = fd_workspace.record(repo, case, work, patch)
    require_equal(change, fd_workspace.Change(files=2, lines=5))
    assert b"+x = 1\r\n" in patch.read_bytes()
    assert not (tmp_path / "record.git").exists()


@pytest.mark.skipif(sys.platform == "win32", reason="the test makes a symlink")
def test_a_grader_file_is_never_written_through_a_link(tmp_path: Path) -> None:
    work, outside = tmp_path / "work", tmp_path / "outside"
    work.mkdir()
    outside.mkdir()
    (outside / "victim.py").write_text("keep", encoding="utf-8")
    (work / "file.py").symlink_to(outside / "victim.py")
    fd_workspace.overlay(work, "file.py", "new")
    require_equal((outside / "victim.py").read_text(encoding="utf-8"), "keep")
    require_equal((work / "file.py").read_text(encoding="utf-8"), "new")
    (work / "tests").symlink_to(outside)
    with pytest.raises(HarnessError, match="outside the workspace"):
        fd_workspace.overlay(work, "tests/test_a.py", "new")


def test_a_relax_edit_applies_once_or_is_refused(repo: Path, case: fd_cases.Case) -> None:
    edit = {"file": "tests/test_calc.py", "old": "  # note", "new": ""}
    text = fd_grade.hidden_text(repo, case._replace(relax=[edit]), "tests/test_calc.py")
    assert "# note" not in text
    with pytest.raises(HarnessError, match="matches 0 times"):
        fd_grade.hidden_text(
            repo, case._replace(relax=[edit | {"old": "gone"}]), "tests/test_calc.py"
        )


def test_a_unit_passes_only_when_every_parameter_set_passes(tmp_path: Path) -> None:
    report = tmp_path / "junit.xml"
    report.write_text(
        '<testsuites><testsuite><testcase classname="t" name="a[1]"/>'
        '<testcase classname="t" name="a[2]"><failure/></testcase>'
        '<testcase classname="t" name="b"/><testcase classname="t" name="c"><error/></testcase>'
        '<testcase classname="t" name="d"><skipped/></testcase></testsuite></testsuites>',
        encoding="utf-8",
    )
    require_equal(fd_grade.read_units(report), {"t::a": False, "t::b": True, "t::c": False})


@pytest.mark.parametrize(
    "text",
    [
        b'<!DOCTYPE a [<!ENTITY x "y">]><testsuite><testcase classname="t" name="a"/></testsuite>',
        b'<!doctype a><testsuite><testcase classname="t" name="a"/></testsuite>',
        b'<testsuite><testcase classname="t" name="a"/>',
        '<testsuite><testcase classname="t" name="a"/></testsuite>'.encode("utf-16"),
        b"",
    ],
)
def test_a_tampered_or_damaged_report_counts_as_no_result(tmp_path: Path, text: bytes) -> None:
    report = tmp_path / "junit.xml"
    report.write_bytes(text)
    require_equal(fd_grade.read_units(report), {})


@pytest.mark.parametrize(
    ("units", "score", "one_shot", "harmed"),
    [
        ({"h1": True, "h2": True, "g": True, "skip": False}, 1.0, True, False),
        ({"h1": True, "h2": False, "g": True}, 0.5, False, False),
        ({"h1": True, "h2": True, "g": False}, 0.0, False, True),
        ({"h1": True, "h2": True}, 0.0, False, True),
        ({}, 0.0, False, True),
    ],
)
def test_the_score_is_the_share_found_and_zero_after_harm(
    case: fd_cases.Case, units: dict[str, bool], score: float, one_shot: bool, harmed: bool
) -> None:
    result = fd_grade.verdict(case._replace(hidden=["h1", "h2"], ignore=["skip"]), units)
    require_equal(
        (result["score"], result["one_shot"], result["harmed"]), (score, one_shot, harmed)
    )


def test_a_control_scores_on_harm_alone(case: fd_cases.Case) -> None:
    control = case._replace(kind="control", hidden=[])
    require_equal(fd_grade.verdict(control, {"g": True})["score"], 1.0)
    require_equal(fd_grade.verdict(control, {"g": False})["score"], 0.0)


@pytest.fixture
def unjailed(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> Any:
    """Run the toy tests with this interpreter and no jail. The toy code is our own."""
    import sys

    monkeypatch.setattr(fd_assets, "binds", lambda *_: [])
    monkeypatch.setattr(wv_arms, "jail_command", lambda argv, *_: argv)
    venv = Path(sys.executable).parent
    return wv_arms.Assets("0" * 40, tmp_path, None, None, sys.executable, venv)


def test_the_draft_scores_zero_and_the_fix_scores_full_marks(
    repo: Path, case: fd_cases.Case, tmp_path: Path, unjailed: Any
) -> None:
    draft, fix = fd_corpus.both(repo, case, unjailed, tmp_path / "cache", 60)
    require_equal((draft["score"], fix["score"]), (0.0, 1.0))
    require_equal(fd_corpus.problems(case, draft, fix), [])
    require_equal(fd_corpus.measure(case, draft, fix), {"ignore": [], "guard": 1})
    require_equal(list((tmp_path / "cache" / "check").iterdir()), [])


def test_an_unsound_case_is_named(case: fd_cases.Case) -> None:
    good = {"broken": [], "lost": 0, "found": 1, "hidden": 1}
    found = fd_corpus.problems(case, good, good | {"found": 0, "broken": ["g"], "lost": 2})
    require_equal(len(found), 4)
    assert "1 hidden test(s) pass on the draft" in found[2]


def test_a_test_run_that_writes_no_report_scores_zero(
    repo: Path, case: fd_cases.Case, tmp_path: Path, unjailed: Any
) -> None:
    patch = tmp_path / "patch.diff"
    patch.touch()
    broken = unjailed._replace(python="/bin/false")
    result = fd_grade.grade(repo, case, patch, broken, tmp_path / "scratch", 60)
    require_equal((result["score"], result["harmed"]), (0.0, True))


def test_a_case_file_round_trips_through_load(tmp_path: Path, case: fd_cases.Case) -> None:
    doc = json.loads(fd_cli.CASES.read_text(encoding="utf-8")) | {"cases": [case._asdict()]}
    path = tmp_path / "cases.json"
    path.write_text(json.dumps(doc), encoding="utf-8")
    require_equal(fd_cases.load(path).cases, [case])
