"""Tests for the review-fix-presence eval runner (issue #7897)."""

from __future__ import annotations

import json
import os
import subprocess
import sys
import types
from pathlib import Path
from typing import Any
from unittest.mock import patch

import pytest

from scripts.eval import eval_review_fix_presence as runner

_SHA = "a" * 40


def _case(**changes: Any) -> dict[str, Any]:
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


def _write(path: Path, cases: object) -> Path:
    path.write_text(json.dumps({"cases": cases}), encoding="utf-8")
    return path


def _git(repo: Path, *args: str) -> str:
    env = {
        "PATH": os.environ["PATH"],
        "HOME": str(repo),
        "GIT_AUTHOR_NAME": "t",
        "GIT_AUTHOR_EMAIL": "t@example.com",
        "GIT_COMMITTER_NAME": "t",
        "GIT_COMMITTER_EMAIL": "t@example.com",
        "GIT_CONFIG_GLOBAL": os.devnull,
        "GIT_CONFIG_SYSTEM": os.devnull,
    }
    result = subprocess.run(
        ["git", "-C", str(repo), *args],
        capture_output=True,
        text=True,
        encoding="utf-8",
        check=True,
        env=env,
    )
    return result.stdout.strip()


def _commit(repo: Path, text: str) -> str:
    (repo / "a.txt").write_text(text, encoding="utf-8")
    _git(repo, "add", "-A")
    _git(repo, "commit", "-q", "-m", "c")
    return _git(repo, "rev-parse", "HEAD")


@pytest.fixture
def history(tmp_path: Path) -> tuple[Path, str, str]:
    """A repository where the fix is present at one commit and reverted at the next."""
    repo = tmp_path / "repo"
    repo.mkdir()
    _git(repo, "init", "-q", "-b", "main")
    _commit(repo, "one plain line\n")
    fix = _commit(repo, "a guarded reader that checks every single field\n")
    reverted = _commit(repo, "one plain line\n")
    return repo, fix, reverted


def test_the_committed_corpus_loads_and_keeps_both_sets_and_labels() -> None:
    cases = runner.load_corpus(runner.CORPUS)
    assert {(case["set"], case["label"]) for case in cases} == {
        (name, label) for name in ("tuning", "validation") for label in ("present", "absent")
    }


def test_the_committed_corpus_holds_the_case_the_issue_reports() -> None:
    cases = runner.load_corpus(runner.CORPUS)
    reported = [
        case for case in cases if case["pr"] == 7762 and case["sha"].startswith("e34d51efd")
    ]
    assert [case["label"] for case in reported] == ["absent"]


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
def test_a_malformed_case_is_a_corpus_error(tmp_path: Path, changes: dict[str, Any]) -> None:
    with pytest.raises(runner.CorpusError):
        runner.load_corpus(_write(tmp_path / "c.json", [_case(**changes)]))


@pytest.mark.parametrize("cases", [[], [_case(), _case()], "text"])
def test_an_empty_or_repeating_corpus_is_an_error(tmp_path: Path, cases: object) -> None:
    with pytest.raises(runner.CorpusError):
        runner.load_corpus(_write(tmp_path / "c.json", cases))


def test_score_counts_each_outcome() -> None:
    outcomes = [(True, "absent"), (True, "present"), (False, "absent"), (False, "present")]
    rows = [{"flagged": flagged, "label": label} for flagged, label in outcomes]
    assert runner.score(rows) == {
        "cases": 4,
        "absent": 2,
        "hits": 1,
        "false_alarms": 1,
        "misses": 1,
        "precision": 0.5,
        "recall": 0.5,
        "f1": 0.5,
    }


def test_score_without_a_flag_or_a_label_gives_no_ratio() -> None:
    score = runner.score([{"flagged": False, "label": "present"}])
    assert (score["precision"], score["recall"], score["f1"]) == (None, None, None)


def test_run_scores_the_working_tree_checker(history: tuple[Path, str, str]) -> None:
    repo, fix, reverted = history
    cases = [
        _case(id="gone", head=reverted, sha=fix),
        _case(id="kept", head=fix, sha=fix, label="present"),
    ]
    with patch.object(runner, "plugin_root") as plugin_root:
        plugin_root.return_value.__enter__.return_value = runner.ROOT / "src" / "claude"
        result = runner.run(cases, repo, None)
    assert (result["all"]["hits"], result["all"]["f1"], result["errors"]) == (1, 1.0, [])


def test_ref_reads_the_plugin_tree_of_that_commit(tmp_path: Path) -> None:
    repo = tmp_path / "repo"
    (repo / "src" / "claude").mkdir(parents=True)
    _git(repo, "init", "-q", "-b", "main")
    marker = repo / "src" / "claude" / "marker"
    marker.write_text("old", encoding="utf-8")
    old = _commit(repo, "x\n")
    marker.write_text("new", encoding="utf-8")
    with runner.plugin_root(repo, old) as plugin:
        assert (plugin / "marker").read_text(encoding="utf-8") == "old"
    assert not plugin.exists()


def test_a_commit_outside_the_head_is_an_error_not_a_score(
    history: tuple[Path, str, str],
) -> None:
    repo, fix, reverted = history
    build_report = runner.load_build_report(runner.ROOT / "src" / "claude")
    with pytest.raises(runner.GitError, match="did not resolve as an ancestor"):
        runner.judge(_case(head=fix, sha=reverted), build_report, repo)


def test_loading_a_checker_leaves_an_imported_one_in_place(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    mine = types.ModuleType(runner._CHECKER)
    monkeypatch.setitem(sys.modules, runner._CHECKER, mine)
    monkeypatch.delitem(sys.modules, "commit_ancestry", raising=False)
    runner.load_build_report(runner.ROOT / "src" / "claude")
    assert sys.modules[runner._CHECKER] is mine
    assert "commit_ancestry" not in sys.modules


def test_only_missing_heads_are_fetched(history: tuple[Path, str, str]) -> None:
    repo, fix, reverted = history
    here = _case(id="here", head=reverted, sha=fix)
    real_git = runner._git
    fetched: list[tuple[str, ...]] = []

    def git(target: Path, *args: str) -> bytes:
        if args[0] == "fetch":
            fetched.append(args)
            return b""
        return real_git(target, *args)

    with patch.object(runner, "_git", side_effect=git):
        runner.fetch_missing_heads(repo, [here])
        assert fetched == []
        runner.fetch_missing_heads(repo, [here, _case(id="gone", pr=77)])
    assert fetched[0][-1] == "refs/pull/77/head"
    assert len(fetched) == 1


def test_main_exit_codes(
    tmp_path: Path, history: tuple[Path, str, str], capsys: pytest.CaptureFixture[str]
) -> None:
    repo, fix, reverted = history
    common = ["--no-fetch", "--repo", str(repo)]
    good = _write(tmp_path / "good.json", [_case(head=reverted, sha=fix)])
    with patch.object(runner, "plugin_root") as plugin_root:
        plugin_root.return_value.__enter__.return_value = runner.ROOT / "src" / "claude"
        assert runner.main(["--corpus", str(good), *common]) == 0
    assert json.loads(capsys.readouterr().out)["all"]["hits"] == 1
    assert runner.main(["--corpus", str(tmp_path / "none.json"), *common]) == 2
    assert runner.main(["--corpus", str(good), "--ref=--output=x", *common]) == 2
    assert runner.main(["--corpus", str(good), "--ref", "no-such-ref", *common]) == 3
