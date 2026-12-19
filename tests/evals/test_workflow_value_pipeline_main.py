"""Tests for the exit code of each `wv_pipeline.main` subcommand.

The heavy functions are monkeypatched, so no model call, no provider, and no run folder is
read. The tests check the dispatch: the exit code, the printed line, and the arguments
that each branch passes on.
"""

from __future__ import annotations

import json
from typing import TYPE_CHECKING

import pytest

from evals.workflow_value import wv_arms, wv_pipeline
from evals.workflow_value.wv_types import HarnessError
from tests.require_support import require as verify
from tests.require_support import require_equal as verify_equal

if TYPE_CHECKING:
    from pathlib import Path

    from evals.workflow_value.wv_types import Json

NO_PROVIDER = "set ANTHROPIC_BASE_URL and ANTHROPIC_AUTH_TOKEN for the provider endpoint"


def _refuse(*_args: Json, **_kwargs: Json) -> None:
    pytest.fail("the dispatch called a function that this branch must not call")


@pytest.fixture
def provider_set(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(wv_arms, "provider", lambda: ("https://provider.invalid", "token"))


@pytest.fixture
def provider_missing(monkeypatch: pytest.MonkeyPatch) -> None:
    def missing() -> None:
        raise HarnessError(NO_PROVIDER)

    monkeypatch.setattr(wv_arms, "provider", missing)
    monkeypatch.setattr(wv_pipeline, "run_judge", _refuse)
    monkeypatch.setattr(wv_pipeline, "calibrate", _refuse)


def _served(tmp_path: Path) -> Path:
    served = tmp_path / "served.json"
    served.write_text(json.dumps({"s1": ["m1"]}), encoding="utf-8")
    return served


@pytest.mark.parametrize(("changed", "code"), [([], 0), (["a"], 1), (["a", "b"], 1)])
def test_confirm_models_exits_1_when_any_attempt_became_void(
    changed: list[str],
    code: int,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    seen: list[Json] = []

    def confirm(runs: Path, served: Json, *, finalize_missing: bool) -> list[str]:
        seen.append((runs, served, finalize_missing))
        return changed

    monkeypatch.setattr(wv_pipeline, "confirm_models", confirm)
    argv = ["confirm-models", "--runs", str(tmp_path), "--served", str(_served(tmp_path))]
    verify_equal(wv_pipeline.main(argv), code)
    verify_equal(seen, [(tmp_path, {"s1": ["m1"]}, False)])
    verify_equal(capsys.readouterr().out, f"{len(changed)} attempts became void\n")


@pytest.mark.usefixtures("provider_set")
@pytest.mark.parametrize(("faults", "code"), [(0, 0), (1, 1), (7, 1)])
def test_judge_exits_1_when_a_judge_fault_remains(
    faults: int, code: int, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    seen: list[Json] = []

    def judge(runs: Path, tasks: Json, cfg: Json, workers: int) -> int:
        seen.append((runs, sorted(tasks), "arm_commit" in cfg, workers))
        return faults

    monkeypatch.setattr(wv_pipeline, "run_judge", judge)
    verify_equal(wv_pipeline.main(["judge", "--runs", str(tmp_path), "--workers", "3"]), code)
    verify_equal(len(seen), 1)
    verify_equal((seen[0][0], seen[0][3]), (tmp_path, 3))
    verify(seen[0][2], "the judge branch must pass the protocol it read")


@pytest.mark.usefixtures("provider_set")
def test_judge_uses_4_workers_by_default(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    workers: list[int] = []

    def run_judge(_runs: Json, _tasks: Json, _cfg: Json, count: int) -> int:
        workers.append(count)
        return 0

    monkeypatch.setattr(wv_pipeline, "run_judge", run_judge)
    verify_equal(wv_pipeline.main(["judge", "--runs", str(tmp_path)]), 0)
    verify_equal(workers, [4])


@pytest.mark.usefixtures("provider_set")
@pytest.mark.parametrize(
    "case",
    [([], 0, "\n"), (["case a read wrongly"], 1, "case a read wrongly\n")],
    ids=["all-right", "one-wrong"],
)
def test_calibrate_exits_1_when_a_case_was_read_wrongly(
    case: tuple[list[str], int, str],
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    wrong, code, printed = case
    monkeypatch.setattr(wv_pipeline, "calibrate", lambda *_a: wrong)
    verify_equal(wv_pipeline.main(["calibrate", "--runs", str(tmp_path)]), code)
    verify_equal(capsys.readouterr().out, printed)


@pytest.mark.usefixtures("provider_missing")
@pytest.mark.parametrize("cmd", ["judge", "calibrate"])
def test_judge_and_calibrate_exit_2_when_the_provider_is_not_set(
    cmd: str, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    verify_equal(wv_pipeline.main([cmd, "--runs", str(tmp_path)]), 2)
    verify_equal(capsys.readouterr().err, f"error: {NO_PROVIDER}\n")


@pytest.mark.parametrize("code", [0, 1])
def test_rows_returns_the_exit_code_of_rows_command(
    code: int, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    seen: list[Json] = []

    def rows(runs: Path, tasks: Json, out: Path) -> int:
        seen.append((runs, "scored_fixtures" in tasks, out))
        return code

    monkeypatch.setattr(wv_pipeline, "rows_command", rows)
    monkeypatch.setattr(wv_arms, "provider", _refuse)
    out = tmp_path / "runs.jsonl"
    verify_equal(wv_pipeline.main(["rows", "--runs", str(tmp_path), "--out", str(out)]), code)
    verify_equal(seen, [(tmp_path, True, out)])


def test_a_missing_protocol_file_raises_before_any_subcommand_runs(tmp_path: Path) -> None:
    argv = ["rows", "--runs", str(tmp_path), "--out", "o", "--protocol", str(tmp_path / "no.json")]
    with pytest.raises(FileNotFoundError):
        wv_pipeline.main(argv)


@pytest.mark.parametrize(
    "argv",
    [
        [],
        ["bogus"],
        ["judge"],
        ["rows", "--runs", "r"],
        ["confirm-models", "--runs", "r"],
        ["judge", "--runs", "r", "--workers", "many"],
    ],
    ids=["no-command", "unknown-command", "no-runs", "no-out", "no-served", "bad-workers"],
)
def test_a_usage_error_exits_2(argv: list[str], capsys: pytest.CaptureFixture[str]) -> None:
    with pytest.raises(SystemExit) as raised:
        wv_pipeline.main(argv)
    verify_equal(raised.value.code, 2)
    verify("usage:" in capsys.readouterr().err)
