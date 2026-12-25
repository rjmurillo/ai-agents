"""The new-issue-usage-errors eval: every case at its floor, and a broken case is loud."""

from __future__ import annotations

import json
from typing import TYPE_CHECKING, Any

import pytest

from scripts.eval import eval_new_issue_usage_errors as runner

if TYPE_CHECKING:
    from pathlib import Path

CASES = json.loads(runner.DEFAULT_CASES.read_text(encoding="utf-8"))["cases"]
AGENT = {"--title": "T", "--source": "agent", "--signal": "run 1 failed"}
NEEDS_BLOCKED_BY = {"named": "--blocked-by is required", "set": {"--blocked-by": "Bob on CI"}}


def _cases_file(folder: Path, *cases: dict[str, Any]) -> list[str]:
    path = folder / "cases.json"
    path.write_text(json.dumps({"cases": cases}), encoding="utf-8")
    return ["--cases", str(path)]


def _case(fixes: list[dict[str, Any]], **args: str) -> dict[str, Any]:
    return {"id": "c", "group": "g", "args": {**AGENT, **args}, "fixes": fixes}


@pytest.mark.parametrize("case", CASES, ids=lambda case: case["id"])
def test_every_case_is_at_its_floor(case: dict[str, Any]) -> None:
    result = runner.score(case)
    assert result.failed_runs == result.floor


def test_the_report_counts_the_failed_runs(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert runner.main(_cases_file(tmp_path, _case([NEEDS_BLOCKED_BY]))) == runner.EXIT_OK
    assert "failed runs: 1 (floor 1)" in capsys.readouterr().out


def test_a_script_that_names_one_error_per_run_is_above_the_floor(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    """The negative control: the old behavior costs two runs and exits 1."""
    script = tmp_path / "one_error.py"
    script.write_text(
        "import json, sys\n"
        "for flag in ('--blocked-by', '--signal'):\n"
        "    if not any(arg.startswith(flag + '=') for arg in sys.argv):\n"
        "        print(json.dumps({'Error': {'Message': flag + ' is required'}}))\n"
        "        sys.exit(2)\n",
        encoding="utf-8",
    )
    monkeypatch.setattr(runner, "NEW_ISSUE", script)
    needs_signal = {"named": "--signal is required", "set": {"--signal": "run 1"}}
    case = {**_case([NEEDS_BLOCKED_BY, needs_signal]), "args": {"--title": "T"}}
    assert runner.main(_cases_file(tmp_path, case)) == runner.EXIT_ABOVE_FLOOR
    assert "failed runs: 2 (floor 1)" in capsys.readouterr().out


@pytest.mark.parametrize(
    ("fixes", "args", "reason"),
    [
        ([], {}, "names no open defect"),
        ([{"named": "never printed"}], {"--blocked-by": "Bob on CI"}, "with an open defect"),
    ],
    ids=["unlisted-defect", "defect-not-reported"],
)
def test_a_broken_case_exits_2(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    fixes: list[dict[str, Any]],
    args: dict[str, str],
    reason: str,
) -> None:
    assert runner.main(_cases_file(tmp_path, _case(fixes, **args))) == runner.EXIT_CONFIG
    assert reason in capsys.readouterr().err


def test_an_unreadable_cases_file_exits_2(tmp_path: Path) -> None:
    assert runner.main(["--cases", str(tmp_path / "none.json")]) == runner.EXIT_CONFIG
