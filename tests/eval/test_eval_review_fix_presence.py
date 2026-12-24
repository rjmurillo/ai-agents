"""Tests for the review-fix-presence eval runner (issue #7897)."""

from __future__ import annotations

import json
import shutil
import sys
import types
from pathlib import Path
from typing import TYPE_CHECKING
from unittest.mock import patch

import pytest

from scripts.eval import eval_review_fix_presence as runner
from tests.lib.expectations import expect, expect_equal
from tests.skills.review.codeql_repo_fixture import git as _git

if TYPE_CHECKING:
    from collections.abc import Callable

_SHA = "a" * 40


def _case(**changes: str | int | None) -> runner.Case:
    case = {
        "id": "C1",
        "set": "tuning",
        "pr": 1,
        "head": _SHA,
        "sha": _SHA,
        "path": "a.txt",
        "label": "absent",
    }
    return {**case, **changes}


def _write(path: Path, cases: list[runner.Case] | str) -> Path:
    path.write_text(json.dumps({"cases": cases}), encoding="utf-8")
    return path


def _commit(repo: Path, text: str) -> str:
    (repo / "a.txt").write_text(text, encoding="utf-8")
    _git(repo, "add", "-A")
    _git(repo, "commit", "-q", "-m", "c")
    return _git(repo, "rev-parse", "HEAD")


# The fix is present at one commit and reverted at the next.
@pytest.fixture
def history(tmp_path: Path) -> tuple[Path, str, str]:
    repo = tmp_path / "repo"
    repo.mkdir()
    _git(repo, "init", "-q", "-b", "main")
    _commit(repo, "one plain line\n")
    fix = _commit(repo, "a guarded reader that checks every single field\n")
    reverted = _commit(repo, "one plain line\n")
    return repo, fix, reverted


# The runner's main on the test repository, with a copy of this checkout's checker
# and one good corpus at good.json.
@pytest.fixture
def main_in(history: tuple[Path, str, str], tmp_path: Path) -> Callable[..., int]:
    repo, fix, reverted = history
    _write(tmp_path / "good.json", [_case(head=reverted, sha=fix)])
    marker = repo / runner.PLUGIN / "marker"
    marker.parent.mkdir(parents=True)
    marker.write_text("no checker here", encoding="utf-8")
    _commit(repo, "one plain line\n")
    _git(repo, "tag", "no-checker")
    for part in ("lib", runner._SCRIPTS):
        shutil.copytree(runner.ROOT / runner.PLUGIN / part, repo / runner.PLUGIN / part)
    return lambda *args: runner.main(["--no-fetch", "--repo", str(repo), *args])


def test_the_committed_corpus_loads_and_keeps_both_sets_and_labels() -> None:
    cases = runner.load_corpus(runner.CORPUS)
    expect_equal(
        {(case["set"], case["label"]) for case in cases},
        {(name, label) for name in ("tuning", "validation") for label in ("present", "absent")},
    )


# Issue #7897 reports PR #7762, where commit e34d51efd was reverted.
def test_the_committed_corpus_holds_the_case_the_issue_reports() -> None:
    cases = runner.load_corpus(runner.CORPUS)
    reported = [case["label"] for case in cases if case["sha"].startswith("e34d51efd")]
    expect_equal(reported, ["absent"])


@pytest.mark.parametrize(
    "changes",
    [
        {"label": "unclear"},
        {"sha": "abc1234"},
        {"head": "--upload-pack=x"},
        {"pr": 0},
        {"path": ""},
        {"id": None},
    ],
)
def test_a_malformed_case_is_a_corpus_error(tmp_path: Path, changes: runner.Case) -> None:
    with pytest.raises(runner.EvalError):
        runner.load_corpus(_write(tmp_path / "c.json", [_case(**changes)]))


@pytest.mark.parametrize("cases", [[], [_case(), _case()], "text"])
def test_an_empty_or_repeating_corpus_is_an_error(
    tmp_path: Path, cases: list[runner.Case] | str
) -> None:
    with pytest.raises(runner.EvalError):
        runner.load_corpus(_write(tmp_path / "c.json", cases))


def test_score_counts_each_outcome() -> None:
    outcomes = [(True, "absent"), (True, "present"), (False, "absent"), (False, "present")]
    rows = [{"flagged": flagged, "label": label} for flagged, label in outcomes]
    expect_equal(
        runner.score(rows),
        {
            "cases": 4,
            "absent": 2,
            "hits": 1,
            "false_alarms": 1,
            "misses": 1,
            "precision": 0.5,
            "recall": 0.5,
            "f1": 0.5,
        },
    )


def test_score_without_a_flag_or_a_label_gives_no_ratio() -> None:
    score = runner.score([{"flagged": False, "label": "present"}])
    expect_equal((score["precision"], score["recall"], score["f1"]), (None, None, None))


def test_run_scores_the_working_tree_checker(history: tuple[Path, str, str]) -> None:
    repo, fix, reverted = history
    cases = [
        _case(id="gone", head=reverted, sha=fix),
        _case(id="kept", head=fix, sha=fix, label="present"),
    ]
    with patch.object(runner, "plugin_root") as plugin_root:
        plugin_root.return_value.__enter__.return_value = runner.ROOT / "src" / "claude"
        result = runner.run(cases, repo, None)
    expect_equal((result["all"]["hits"], result["all"]["f1"], result["errors"]), (1, 1.0, []))


def test_ref_reads_the_plugin_tree_of_that_commit(tmp_path: Path) -> None:
    repo = tmp_path / "repo"
    (repo / "src" / "claude").mkdir(parents=True)
    _git(repo, "init", "-q", "-b", "main")
    marker = repo / "src" / "claude" / "marker"
    marker.write_text("old", encoding="utf-8")
    old = _commit(repo, "x\n")
    marker.write_text("new", encoding="utf-8")
    with runner.plugin_root(repo, old) as plugin:
        expect_equal((plugin / "marker").read_text(encoding="utf-8"), "old")
    expect(not plugin.exists(), f"{plugin} is still there")


def test_a_commit_outside_the_head_is_an_error_not_a_score(
    history: tuple[Path, str, str],
) -> None:
    repo, fix, reverted = history
    build_report = runner.load_build_report(runner.ROOT / "src" / "claude")
    with pytest.raises(runner.EvalError, match="did not resolve as an ancestor"):
        runner.judge(_case(head=fix, sha=reverted), build_report, repo)


def test_loading_a_checker_leaves_an_imported_one_in_place(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    mine = types.ModuleType(runner.CHECKER)
    monkeypatch.setitem(sys.modules, runner.CHECKER, mine)
    monkeypatch.delitem(sys.modules, "commit_ancestry", raising=False)
    runner.load_build_report(runner.ROOT / "src" / "claude")
    expect(sys.modules[runner.CHECKER] is mine, "the imported checker was replaced")
    expect("commit_ancestry" not in sys.modules, "the private copy stayed imported")


# Python takes the checker from another folder on its path when the plugin has none.
@pytest.mark.parametrize(
    ("others", "message"),
    [([], "no usable checker"), ([runner.ROOT / runner.PLUGIN / runner._SCRIPTS], "loaded ")],
)
def test_a_plugin_without_a_checker_is_an_error(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, others: list[Path], message: str
) -> None:
    kept = [entry for entry in sys.path if not (Path(entry) / f"{runner.CHECKER}.py").exists()]
    monkeypatch.setattr(sys, "path", [*kept, *map(str, others)])
    with pytest.raises(runner.EvalError, match=message) as raised:
        runner.load_build_report(tmp_path)
    expect_equal(raised.value.exit_code, 2)


def test_only_missing_heads_are_fetched_in_batches(history: tuple[Path, str, str]) -> None:
    repo, fix, reverted = history
    here = _case(id="here", head=reverted, sha=fix)
    gone = [_case(id=f"gone{number}", pr=number) for number in range(1, 13)]
    with patch.object(runner, "git_output") as git_output:
        runner.fetch_missing_heads(repo, [here])
        expect_equal(git_output.call_args_list, [])
        runner.fetch_missing_heads(repo, [here, *gone])
    refs = [
        [arg for arg in call.args if str(arg).startswith("refs/")]
        for call in git_output.call_args_list
    ]
    expect_equal([len(batch) for batch in refs], [10, 2])
    expect_equal(refs[1], ["refs/pull/11/head", "refs/pull/12/head"])


@pytest.mark.parametrize(
    ("corpus", "options", "code"),
    [
        ("good.json", [], 0),
        ("none.json", [], 2),
        ("good.json", ["--ref=--output=x"], 2),
        ("good.json", ["--ref", "no-such-ref"], 3),
        ("good.json", ["--ref", "no-checker"], 2),
    ],
)
def test_main_exit_codes(
    tmp_path: Path, main_in: Callable[..., int], corpus: str, options: list[str], code: int
) -> None:
    expect_equal(main_in("--corpus", str(tmp_path / corpus), *options), code)
