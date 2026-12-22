"""Tests for the finish-the-draft corpus, workspace, and grader. No model and no network."""

from __future__ import annotations

import json
import sys
from pathlib import Path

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
from evals.workflow_value.wv_types import Doc, HarnessError
from tests.require_support import require as verify
from tests.require_support import require_equal as verify_equal

NAMED = "tests.test_calc::test_"
OLD_TEST = "from calc import add\n\n\ndef test_adds():\n    assert add(1, 2) == 3\n"
FIX_TEST = OLD_TEST + "\n\ndef test_text():\n    assert add('1', 2) == 3  # note\n"


def _git(repo: Path, *args: str) -> str:
    return fd_cases.git(repo, *args).strip()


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
    """Make an empty repository.

    Returns:
        Its folder.
    """
    folder = tmp_path / "repo"
    folder.mkdir()
    _git(folder, "init", "-q", "-b", "main")
    return folder


@pytest.fixture
def case(repo: Path) -> fd_cases.Case:
    """Commit a toy pull request to `repo`: a base, a draft, and a fix.

    Returns:
        The case that describes it.
    """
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


@pytest.fixture
def bench(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> fd_grade.Bench:
    """Run the toy tests with this interpreter and no jail. The toy code is our own.

    Returns:
        A bench over the toy repository.
    """
    monkeypatch.setattr(fd_assets, "binds", lambda *_: [])
    monkeypatch.setattr(wv_arms, "jail_command", lambda argv, *_: argv)
    venv = Path(sys.executable).parent
    assets = wv_arms.Assets("0" * 40, tmp_path, None, None, sys.executable, venv)
    return fd_grade.Bench(tmp_path / "repo", assets, 60)


def test_the_committed_corpus_is_well_formed() -> None:
    corpus = fd_cases.load(fd_cli.CORPUS)
    finish = [case for case in corpus.cases if case.kind == fd_cases.FINISH]
    verify_equal(len(finish), 33)
    verify_equal(len(corpus.cases) - len(finish), 6)
    verify("{title}" in corpus.prompt)
    verify_equal([case.id for case in corpus.cases if case.guard < 1], [])
    verify(all(name.startswith(tuple(_modules(case))) for case in finish for name in case.hidden))


def _modules(case: fd_cases.Case) -> list[str]:
    return [path.removesuffix(".py").replace("/", ".") for path in case.tests]


def test_no_prompt_names_the_defect_or_the_fix() -> None:
    corpus = fd_cases.load(fd_cli.CORPUS)
    for case in corpus.cases:
        prompt = fd_run.prompt_for(corpus, case)
        verify(case.title in prompt)
        verify(case.defect not in prompt)
        verify(case.fix not in prompt)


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
def test_a_bad_case_is_named(case: fd_cases.Case, change: Doc, message: str) -> None:
    row = case._asdict() | change
    found = fd_cases.problems({"settings": {}}, {"pr-1": row})
    verify(any(message in line for line in found), f"{message} is not in {found}")


def test_a_misnamed_file_and_a_missing_setting_are_named(case: fd_cases.Case) -> None:
    found = fd_cases.problems({}, {"pr-2": case._asdict()})
    verify("pr-2.json holds the case pr-1" in found)
    verify("settings.model is missing" in found)


def _corpus(folder: Path, case: fd_cases.Case) -> Path:
    """Write a corpus with one case.

    Returns:
        Its folder.
    """
    (folder / "cases").mkdir(parents=True)
    shared = (fd_cli.CORPUS / "corpus.json").read_text(encoding="utf-8")
    (folder / "corpus.json").write_text(shared, encoding="utf-8")
    (folder / "cases" / "pr-1.json").write_text(json.dumps(case._asdict()), encoding="utf-8")
    return folder


def test_a_corpus_round_trips_and_its_hash_covers_each_file(
    tmp_path: Path, case: fd_cases.Case
) -> None:
    folder = _corpus(tmp_path / "corpus", case)
    corpus = fd_cases.load(folder)
    verify_equal(corpus.cases, [case])
    for name in ("corpus.json", "cases/pr-1.json"):
        path = folder / name
        text = path.read_text(encoding="utf-8")
        path.write_text(text + "\n", encoding="utf-8")
        verify(fd_cases.load(folder).sha256 != corpus.sha256, f"{name} is not in the hash")
        path.write_text(text, encoding="utf-8")
    verify_equal(fd_cases.load(folder).sha256, corpus.sha256)


@pytest.mark.parametrize("name", ["corpus.json", "cases/pr-1.json"])
@pytest.mark.parametrize("text", ["{", "[]", "{}"])
def test_a_corpus_that_cannot_be_used_is_refused(
    tmp_path: Path, case: fd_cases.Case, name: str, text: str
) -> None:
    folder = _corpus(tmp_path / "corpus", case)
    (folder / name).write_text(text, encoding="utf-8")
    with pytest.raises(HarnessError):
        fd_cases.load(folder)


def test_a_corpus_with_no_case_is_refused(tmp_path: Path, case: fd_cases.Case) -> None:
    folder = _corpus(tmp_path / "corpus", case)
    (folder / "cases" / "pr-1.json").unlink()
    with pytest.raises(HarnessError, match="holds no case"):
        fd_cases.load(folder)


@pytest.mark.parametrize("cap", [0, -1, float("nan"), float("inf"), "3"])
def test_a_limit_that_would_not_limit_is_named(case: fd_cases.Case, cap: float) -> None:
    found = fd_cases.problems({"settings": {"max_run_usd": cap}}, {"pr-1": case._asdict()})
    verify("settings.max_run_usd must be a positive number" in found, str(found))


def test_missing_commits_are_found(repo: Path, case: fd_cases.Case) -> None:
    verify_equal(fd_cases.missing(repo, [case.base, "0" * 40]), ["0" * 40])


def test_a_workspace_holds_the_draft_and_no_trace_of_the_fix(
    repo: Path, case: fd_cases.Case, tmp_path: Path
) -> None:
    gold = fd_workspace.gold_objects(repo, case)
    verify_equal(len(gold), 3)
    work = fd_workspace.build(repo, case, tmp_path / "root")
    verify_equal(
        _git(work, "log", "--all", "--topo-order", "--format=%s").splitlines(), ["Draft", "Base"]
    )
    verify_equal(
        _git(work, "diff", "--name-only", "main").splitlines(), ["calc.py", "tests/test_calc.py"]
    )
    verify_equal(_git(work, "status", "--short"), "")
    verify_equal(_git(work, "remote"), "")
    verify_equal(fd_workspace.present(work, gold), [])
    verify_equal(fd_workspace.present(repo, gold), gold)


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
    verify_equal(change, fd_workspace.Change(files=2, lines=5))
    verify(b"+x = 1\r\n" in patch.read_bytes(), "the patch lost a line ending")
    verify(not (tmp_path / "record.git").exists())


@pytest.mark.skipif(sys.platform == "win32", reason="the test makes a symlink")
def test_a_workspace_swapped_for_a_link_is_not_recorded(
    repo: Path, case: fd_cases.Case, tmp_path: Path
) -> None:
    outside, patch = tmp_path / "outside", tmp_path / "out" / "patch.diff"
    outside.mkdir()
    (outside / "private.txt").write_text("private", encoding="utf-8")
    work = fd_workspace.build(repo, case, tmp_path / "root")
    work.rename(work.with_name("moved"))
    work.symlink_to(outside)
    with pytest.raises(HarnessError, match="replaced its workspace"):
        fd_workspace.record(repo, case, work, patch)
    verify(not patch.exists())


@pytest.mark.skipif(sys.platform == "win32", reason="the test makes a symlink")
def test_a_grader_file_is_never_written_through_a_link(tmp_path: Path) -> None:
    work, outside = tmp_path / "work", tmp_path / "outside"
    work.mkdir()
    outside.mkdir()
    (outside / "victim.py").write_text("keep", encoding="utf-8")
    (work / "file.py").symlink_to(outside / "victim.py")
    verify(fd_workspace.overlay(work, "file.py", "new"))
    verify_equal((outside / "victim.py").read_text(encoding="utf-8"), "keep")
    verify_equal((work / "file.py").read_text(encoding="utf-8"), "new")
    (work / "tests").symlink_to(outside)
    verify(not fd_workspace.overlay(work, "tests/new/deep/test_a.py", "new"))
    verify_equal([path.name for path in outside.iterdir()], ["victim.py"])


def test_a_folder_or_file_in_the_way_of_a_grader_file_is_reported(tmp_path: Path) -> None:
    (tmp_path / "test_a.py").mkdir()
    (tmp_path / "tests").write_text("a file", encoding="utf-8")
    verify(not fd_workspace.overlay(tmp_path, "test_a.py", "new"))
    verify(not fd_workspace.overlay(tmp_path, "tests/test_b.py", "new"))


@pytest.mark.skipif(sys.platform == "win32", reason="the test makes a symlink")
def test_a_patch_that_links_the_tests_away_scores_zero(
    repo: Path, case: fd_cases.Case, tmp_path: Path, bench: fd_grade.Bench
) -> None:
    work = fd_workspace.build(repo, case, tmp_path / "root")
    _git(work, "rm", "-rq", "tests")
    (work / "tests").symlink_to(tmp_path)
    patch = tmp_path / "patch.diff"
    fd_workspace.record(repo, case, work, patch)
    result = fd_grade.grade(bench, case, patch, tmp_path / "scratch")
    verify_equal((result["score"], result["harmed"], result["units"]), (0.0, True, {}))


def test_a_relax_edit_applies_once_or_is_refused(repo: Path, case: fd_cases.Case) -> None:
    edit = {"file": "tests/test_calc.py", "old": "  # note", "new": ""}
    text = fd_grade.hidden_text(repo, case._replace(relax=[edit]), "tests/test_calc.py")
    verify("# note" not in text)
    with pytest.raises(HarnessError, match="matches 0 times"):
        fd_grade.hidden_text(
            repo, case._replace(relax=[edit | {"old": "gone"}]), "tests/test_calc.py"
        )


MIXED_TESTS = """
import pytest


@pytest.mark.parametrize("n", [1, 2])
def test_some(n):
    assert n == 1


class TestBox:
    @pytest.mark.parametrize("text", ["a::b", "[x]"])
    def test_all(self, text):
        assert text


@pytest.mark.skip(reason="no")
def test_skipped():
    pass


@pytest.mark.parametrize("n", [1, pytest.param(2, marks=pytest.mark.skip)])
def test_half_skipped(n):
    pass


@pytest.mark.xfail
def test_expected():
    assert False


@pytest.fixture
def leaky():
    yield
    raise RuntimeError


def test_teardown(leaky):
    pass
"""


def test_a_unit_passes_only_when_every_parameter_set_and_phase_passes(
    tmp_path: Path, bench: fd_grade.Bench
) -> None:
    work = tmp_path / "root" / "work"
    (work / "tests").mkdir(parents=True)
    (work / "tests" / "test_mixed.py").write_text(MIXED_TESTS, encoding="utf-8")
    (work / "tests" / "test_broken.py").write_text("import no_such_module\n", encoding="utf-8")
    mixed = fd_grade.run_tests(work, ["tests/test_mixed.py"], bench)
    want = {"tests.test_mixed::test_some": False, "tests.test_mixed::test_teardown": False}
    verify_equal(mixed, want | {"tests.test_mixed.TestBox::test_all": True})
    broken = fd_grade.run_tests(work, ["tests/test_broken.py"], bench)
    verify_equal(list(broken.values()), [False])


@pytest.mark.parametrize(
    ("raw", "passed"),
    [
        (b"pass t::a\nfail t::b\n", ["t::a"]),
        (b"passed t::a\nPASS t::b\n pass t::c\nskip t::d\n", []),
        (b"\xff\xfe\x00", []),
        (b"", []),
    ],
)
def test_only_a_line_that_says_pass_is_a_pass(
    tmp_path: Path, raw: bytes, passed: list[str]
) -> None:
    report = tmp_path / "report.txt"
    verify_equal(fd_grade.read_units(report), {})
    report.write_bytes(raw)
    verify_equal([name for name, ok in fd_grade.read_units(report).items() if ok], passed)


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
    case: fd_cases.Case, units: dict[str, bool], score: float, *, one_shot: bool, harmed: bool
) -> None:
    result = fd_grade.verdict(case._replace(hidden=["h1", "h2"], ignore=["skip"]), units)
    verify_equal((result["score"], result["one_shot"], result["harmed"]), (score, one_shot, harmed))


def test_a_control_scores_on_harm_alone(case: fd_cases.Case) -> None:
    control = case._replace(kind="control", hidden=[])
    verify_equal(fd_grade.verdict(control, {"g": True})["score"], 1.0)
    verify_equal(fd_grade.verdict(control, {"g": False})["score"], 0.0)


def test_the_draft_scores_zero_and_the_fix_scores_full_marks(
    case: fd_cases.Case, tmp_path: Path, bench: fd_grade.Bench
) -> None:
    draft, fix = fd_corpus.both(bench, case, tmp_path / "cache")
    verify_equal((draft["score"], fix["score"]), (0.0, 1.0))
    verify_equal(fd_corpus.problems(case, draft, fix), [])
    verify_equal(fd_corpus.measure(case, draft, fix), {"ignore": [], "guard": 1})
    verify_equal(list((tmp_path / "cache" / "check").iterdir()), [])


def test_an_unsound_case_is_named(case: fd_cases.Case) -> None:
    good = {"broken": [], "lost": 0, "found": 1, "hidden": 1}
    found = fd_corpus.problems(case, good, good | {"found": 0, "broken": ["g"], "lost": 2})
    verify_equal(len(found), 4)
    verify("pr-1: 1 hidden test(s) pass on the draft" in found, str(found))


def test_a_test_run_that_writes_no_report_scores_zero(
    case: fd_cases.Case, tmp_path: Path, bench: fd_grade.Bench
) -> None:
    patch = tmp_path / "patch.diff"
    patch.touch()
    broken = bench._replace(assets=bench.assets._replace(python="/bin/false"))
    result = fd_grade.grade(broken, case, patch, tmp_path / "scratch")
    verify_equal((result["score"], result["harmed"]), (0.0, True))
