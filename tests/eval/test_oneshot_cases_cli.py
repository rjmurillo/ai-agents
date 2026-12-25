"""Tests for the command line of the one-shot cases (issue #8331)."""

from __future__ import annotations

import json
from contextlib import nullcontext
from functools import partial
from pathlib import Path
from typing import TYPE_CHECKING

import pytest

from scripts.eval import eval_oneshot_cases as cli
from scripts.oneshot_cases import intake
from scripts.oneshot_cases.report import ADMITTING_MODEL
from scripts.oneshot_cases.sandbox import SandboxError
from tests.eval.oneshot_cases_support import SOURCE
from tests.eval.test_oneshot_cases_intake import dump, git, thread
from tests.lib.expectations import expect, expect_equal

if TYPE_CHECKING:
    from scripts.oneshot_cases.plan import Candidate
    from scripts.oneshot_cases.rules import Record
    from scripts.oneshot_cases.solve import Solver

CASE_COST = 3.0


def last_line(capsys: pytest.CaptureFixture[str]) -> Record:
    told: Record = json.loads(capsys.readouterr().out.splitlines()[-1])
    return told


def test_report_writes_then_checks_then_sees_drift(tmp_path: Path) -> None:
    (tmp_path / "runs").mkdir()
    row = {"id": "a", "pr": 1, "status": "ready", "split": "derive", "grader": "g", "hidden": {}}
    (tmp_path / cli.CORPUS).write_text(cli.render_rows([row]), encoding="utf-8")
    base = ["--dir", str(tmp_path), "report"]
    codes = [cli.main(argv) for argv in ([*base, "--check"], base, [*base, "--check"])]
    expect_equal(codes, [cli.EXIT_DRIFT, cli.EXIT_OK, cli.EXIT_OK])


def test_a_missing_corpus_is_a_config_error(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    expect_equal(cli.main(["--dir", str(tmp_path / "none"), "report"]), cli.EXIT_CONFIG)
    expect("FileNotFoundError" in capsys.readouterr().err, "the error has no name")


def fake_build(_repo: Path, _venv: Path, case: Candidate, _scratch: Path) -> Record:
    return {"pr": case.pr, "fix": case.fix, "status": "ready"}


@pytest.mark.parametrize(
    ("before", "flags", "expected"),
    [
        ([], [], ["ready"] * 3),
        (["old"] * 3, [], ["old"] * 3),
        (["fix-does-not-pass", "old", "old"], ["--retry"], ["ready", "old", "old"]),
    ],
)
def test_build_resumes_sorts_and_retries_only_what_a_busy_machine_can_spoil(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    before: list[str],
    flags: list[str],
    expected: list[str],
) -> None:
    row = {"commit": "c", "merge_base": "b", "merged": True, "path": SOURCE}
    found = [{**row, "id": f"R{n}", "pr": n, "fix": f"f{n}"} for n in (3, 1, 2)]
    (tmp_path / "found").write_text(cli.render_rows(found), encoding="utf-8")
    old = [{"pr": n, "fix": f"f{n}", "status": status} for n, status in enumerate(before, 1)]
    (tmp_path / cli.CORPUS).write_text(cli.render_rows(old), encoding="utf-8")
    monkeypatch.setattr(cli, "build_case", fake_build)
    argv = ["--dir", str(tmp_path), "build", "--venv", "v", "--findings", str(tmp_path / "found")]
    expect_equal(cli.main([*argv, *flags]), cli.EXIT_OK)
    rows = cli.read_rows(tmp_path / cli.CORPUS)
    expect_equal([(r["pr"], r["status"]) for r in rows], list(enumerate(expected, 1)))


def test_a_broken_job_does_not_lose_the_rows_of_the_others(tmp_path: Path) -> None:
    def job(name: str) -> list[Record]:
        if name == "b":
            raise SandboxError(name)
        return [{"id": name}]

    out = tmp_path / "rows.jsonl"
    with pytest.raises(SandboxError):
        cli.each_done([partial(job, name) for name in "abc"], 1, out)
    expect_equal(sorted(row["id"] for row in cli.read_rows(out)), ["a", "c"])


def test_a_rerun_file_is_read_after_the_file_it_repeats(tmp_path: Path) -> None:
    row = {"id": "a", "pr": 1, "status": "ready", "split": "derive", "grader": "g", "hidden": {}}
    (tmp_path / cli.CORPUS).write_text(cli.render_rows([row]), encoding="utf-8")
    (tmp_path / "runs").mkdir()
    for name, verdict in (("m", "one-shot"), ("m-retry", "same-defect")):
        ran = {"id": "a", "model": ADMITTING_MODEL, "attempt": 1, "grader": "g", "verdict": verdict}
        (tmp_path / f"runs/{name}.jsonl").write_text(cli.render_rows([ran]), encoding="utf-8")
    expect_equal(cli.main(["--dir", str(tmp_path), "report"]), cli.EXIT_OK)
    told = json.loads((tmp_path / cli.SUMMARY).read_text("utf-8"))
    expect_equal(told["discarded"], {"one-shot": ["a"]})


def test_the_cost_cap_starts_no_further_case(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    ready: Record = {"status": "ready", "split": "derive", "grader": "g", "commit": "c", "fix": "f"}
    ready |= {"merge_base": "b", "findings": []}
    rows = [{**ready, "id": name, "pr": pr} for pr, name in enumerate("abc")]
    (tmp_path / cli.CORPUS).write_text(cli.render_rows(rows), encoding="utf-8")

    def fake(
        _solver: Solver, _case: Candidate, row: Record, _scratch: Path, _attempts: int
    ) -> list[Record]:
        return [{"id": row["id"], "verdict": "one-shot", "cost_usd": CASE_COST}]

    monkeypatch.setattr(cli, "open_gateway", lambda *_: nullcontext())
    monkeypatch.setattr(cli, "run_case", fake)
    argv = ["--dir", str(tmp_path), "run", "--model", "m", "--venv", "v", "--workers", "1"]
    argv += ["--out", "runs/x.jsonl", "--max-cost-usd", str(CASE_COST + 1)]
    expect_equal(cli.main(argv), cli.EXIT_NO_RESULT)
    told = {"attempts": 2, "cost_usd": 2 * CASE_COST, "no_result": [], "over_cost_cap": 1}
    expect_equal(last_line(capsys), told)


def test_only_a_row_the_report_can_use_skips_a_case(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    rows = [
        {"id": name, "pr": pr, "status": "ready", "split": "derive", "grader": "new"}
        for pr, name in enumerate(("done", "old-grader", "other-model"))
    ]
    (tmp_path / cli.CORPUS).write_text(cli.render_rows(rows), encoding="utf-8")
    ran = [
        {"id": "done", "model": "m", "grader": "new"},
        {"id": "old-grader", "model": "m", "grader": "old"},
        {"id": "other-model", "model": "n", "grader": "new"},
    ]
    (tmp_path / "x.jsonl").write_text(cli.render_rows(ran), encoding="utf-8")
    argv = ["--dir", str(tmp_path), "run", "--model", "m", "--venv", "v", "--dry-run"]
    expect_equal(cli.main([*argv, "--out", "x.jsonl", "--max-cost-usd", "1"]), cli.EXIT_OK)
    expect_equal(last_line(capsys)["cases"], 2)


def test_a_stop_during_the_final_write_keeps_the_corpus(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    corpus = tmp_path / cli.CORPUS
    corpus.write_text(cli.render_rows([{"pr": 1, "fix": "f1", "status": "old"}]), encoding="utf-8")
    (tmp_path / "found").write_text("", encoding="utf-8")
    before = corpus.read_text("utf-8")

    def stop(path: Path, text: str, **_: str) -> int:
        with path.open("w", encoding="utf-8") as sink:
            sink.write(text[:3])
        raise OSError

    monkeypatch.setattr(Path, "write_text", stop)
    argv = ["--dir", str(tmp_path), "build", "--venv", "v", "--findings", str(tmp_path / "found")]
    expect_equal(cli.main(argv), cli.EXIT_CONFIG)
    expect_equal(corpus.read_text("utf-8"), before)


@pytest.mark.parametrize("command", ["build", "run"])
def test_a_mount_that_holds_the_home_directory_stops_the_command(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, command: str
) -> None:
    row = {"id": "a", "pr": 1, "status": "ready", "split": "derive", "grader": "g"}
    before = cli.render_rows([row | {"fix": "f1"}])
    (tmp_path / cli.CORPUS).write_text(before, encoding="utf-8")
    (tmp_path / "found").write_text("", encoding="utf-8")
    monkeypatch.setattr(Path, "home", lambda: tmp_path / "venv/me")
    extra = {
        "build": ["--findings", str(tmp_path / "found")],
        "run": ["--model", "m", "--out", "x.jsonl", "--max-cost-usd", "1"],
    }
    argv = ["--dir", str(tmp_path), command, "--venv", str(tmp_path / "venv"), *extra[command]]
    expect_equal(cli.main(argv), cli.EXIT_CONFIG)
    expect_equal((tmp_path / cli.CORPUS).read_text("utf-8"), before)


def test_review_text_may_not_land_in_the_repository(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    root = tmp_path / "repo"
    (root / "evals").mkdir(parents=True)
    monkeypatch.setattr(cli, "REPO_ROOT", root)
    monkeypatch.setattr(cli, "IGNORED", root / "scratch")
    source = tmp_path / "dump.json"
    source.write_text(json.dumps(dump()), encoding="utf-8")
    target = root / "evals" / "admitted.jsonl"
    code = cli.main(["admit", "--dump", str(source), "--out", str(target)])
    expect_equal((code, target.exists()), (cli.EXIT_CONFIG, False))
    expect("review text" in capsys.readouterr().err, "the error does not say why")


def test_admit_then_label_then_resume(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    files = {name: str(tmp_path / name) for name in ("admitted", "labels", "findings")}
    (tmp_path / "dump").write_text(json.dumps(dump(thread(SOURCE, 1))), encoding="utf-8")
    monkeypatch.setattr(intake, "git_run", git)
    argv = ["admit", "--dump", str(tmp_path / "dump"), "--out", files["admitted"]]
    expect_equal(cli.main(argv), cli.EXIT_OK)
    calls: list[int] = []

    def fake(batch: list[Record], _model: str) -> tuple[list[Record], float]:
        calls.append(len(batch))
        if len(calls) == 1:
            detail = "cut off"
            raise intake.LabelError(detail)
        return [{"url": batch[0]["url"], "defect_class": "security"}], 0.25

    monkeypatch.setattr(intake, "label_batch", fake)
    argv = ["label", "--model", "m"]
    for name, path in files.items():
        argv += [f"--{name}", path]
    codes = [cli.main(argv) for _ in range(3)]
    expect_equal(codes, [cli.EXIT_NO_RESULT, cli.EXIT_OK, cli.EXIT_OK])
    expect_equal(calls, [1, 1])
    expect_equal(cli.read_rows(tmp_path / "findings")[0]["defect_class"], "security")


def test_git_that_does_not_answer_is_a_config_error(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    def hang(_args: tuple[str, ...]) -> str:
        raise RuntimeError(SOURCE)

    (tmp_path / "dump").write_text(json.dumps(dump(thread(SOURCE, 1))), encoding="utf-8")
    monkeypatch.setattr(intake, "git_run", hang)
    argv = ["admit", "--dump", str(tmp_path / "dump"), "--out", str(tmp_path / "out")]
    expect_equal(cli.main(argv), cli.EXIT_CONFIG)


def test_the_summary_keeps_one_line_per_key() -> None:
    summary = {"a": [1, 2], "b": {"c": 3}}
    text = cli.render_summary(summary)
    expect_equal((json.loads(text), len(text.splitlines())), (summary, len(summary) + 2))


@pytest.mark.parametrize(
    "flag", ["--limit=-1", "--max-cost-usd=-1", "--max-cost-usd=nan", "--workers=0", "--attempts=0"]
)
def test_a_limit_below_its_range_is_refused(flag: str, capsys: pytest.CaptureFixture[str]) -> None:
    argv = ["run", "--model", "m", "--venv", "v", "--out", "x", "--max-cost-usd", "1", flag]
    with pytest.raises(SystemExit) as stopped:
        cli.main(argv)
    expect_equal(stopped.value.code, cli.EXIT_CONFIG)
    expect(flag.partition("=")[0] in capsys.readouterr().err, "the error does not name the flag")
