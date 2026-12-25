"""Tests for the difficulty audit CLI, cold root, report, and follow-up issue (issue #8334)."""

from __future__ import annotations

import json
from pathlib import Path
from typing import TYPE_CHECKING

import pytest

from tests.eval.difficulty_audit_helpers import (
    MODEL,
    REPO,
    FakeGh,
    FakeRunner,
    RunResult,
    core,
    da,
    host_result,
    host_run,
    make_repo,
    rep,
    runmod,
    write_result,
)
from tests.lib.expectations import expect, expect_equal

if TYPE_CHECKING:
    from collections.abc import Sequence


def run_argv(root: Path, out: Path, *extra: str) -> list[str]:
    base = ["--root", str(root), "run", "--model", MODEL, "--out", str(out)]
    return [*base, "--max-cost-usd", "10", *extra]


def runner_for(repo: Path, runner: FakeRunner | None = None) -> FakeRunner:
    runner = runner or FakeRunner()
    runner.repo = repo
    return runner


def saturated_run(tmp_path: Path, repeats: int = 1) -> tuple[Path, Path]:
    repo = make_repo(tmp_path / "repo")
    runs = [host_run(at=f"2026-12-24T0{i}:00:00Z") for i in range(repeats)]
    result = host_result({f"alpha/S{i}": runs for i in range(5)})
    done = write_result(tmp_path / "a1", "skills", result)
    failed = host_result({"beta/S1": [host_run(passed=False)]})
    write_result(tmp_path / "a1", "agents", failed)
    return repo, done


def report_argv(repo: Path, runs: Path, out: Path, *extra: str) -> list[str]:
    return ["--root", str(repo), "report", str(runs), "--out", str(out), "--commit", "abc", *extra]


def read(out: Path) -> dict:
    return json.loads((out / "report.json").read_text(encoding="utf-8"))


def test_dry_run_prints_the_plan_and_calls_nothing(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    repo = make_repo(tmp_path / "repo")
    runner = runner_for(repo)
    code = da.main(run_argv(repo, tmp_path / "o", "--dry-run", "--runs", "2"), runner=runner)
    expect_equal((code, runner.calls), (0, []))
    plan = json.loads(capsys.readouterr().out)
    expect_equal((plan["cases"], plan["corpora"], plan["planned_calls"]), (5, 2, 10))


def test_the_cold_root_holds_the_cases_and_no_toolkit(tmp_path: Path) -> None:
    repo = make_repo(tmp_path / "repo")
    runner = runner_for(repo)
    expect_equal(da.main(run_argv(repo, tmp_path / "o"), runner=runner), 0)
    files = {str(p.relative_to(runner.roots[0])) for p in runner.roots[0].rglob("*") if p.is_file()}
    cases = {
        f"evals/alpha/S{i}/{f}" for i in range(1, 5) for f in ("prompt.md", "graders/judge.md")
    }
    expect_equal(files, cases | {".claude-plugin/plugin.json"})


def test_a_run_splits_one_ceiling_over_the_trees_and_keeps_its_own_ledger(tmp_path: Path) -> None:
    repo = make_repo(tmp_path / "repo")
    runner = runner_for(repo)
    da.main(run_argv(repo, tmp_path / "o"), runner=runner)
    caps = [c[c.index("--max-cost-usd") + 1] for c in runner.calls]
    expect_equal(caps, ["8.00", "2.00"])
    expect_equal(set(runner.ledgers), {repo / "evals/difficulty-audit/ledger.jsonl"})
    expect(all(c[c.index("--ablation") + 1] == "none" for c in runner.calls), "one arm only")


@pytest.mark.parametrize(
    "bad",
    [
        FakeRunner(timed_out="host timeout"),
        FakeRunner(partial=True),
        FakeRunner(error="no credit"),
        FakeRunner(silent=True),
    ],
)
def test_an_incomplete_pass_exits_one(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], bad: FakeRunner
) -> None:
    repo = make_repo(tmp_path / "repo")
    expect_equal(da.main(run_argv(repo, tmp_path / "o"), runner=runner_for(repo, bad)), 1)
    err = capsys.readouterr().err
    expect("INCOMPLETE: skills" in err, "the reason is on stderr")
    expect("INCOMPLETE: agents" in err, "the second tree still runs")
    expect(bad.partial or "skills/alpha/S4" in err, "each case without a score is named")


def test_a_refused_pass_is_a_config_error(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    repo = make_repo(tmp_path / "repo")
    refused = runner_for(repo, FakeRunner(code=2))
    expect_equal(da.main(run_argv(repo, tmp_path / "o"), runner=refused), 2)
    expect("refused the pass" in capsys.readouterr().err, "the reason is on stderr")


@pytest.mark.parametrize("ceiling", ["0", "-5", "nan", "inf", "many"])
def test_an_unusable_ceiling_never_reaches_the_runner(tmp_path: Path, ceiling: str) -> None:
    repo = make_repo(tmp_path / "repo")
    runner = runner_for(repo)
    argv = [*run_argv(repo, tmp_path / "o"), f"--max-cost-usd={ceiling}"]
    with pytest.raises(SystemExit) as stopped:
        da.main(argv, runner=runner)
    expect_equal((stopped.value.code, runner.calls), (2, []))


def test_an_unknown_corpus_is_a_config_error(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    repo = make_repo(tmp_path / "repo")
    argv = run_argv(repo, tmp_path / "o", "--only", "skills/nope")
    expect_equal(da.main(argv, runner=runner_for(repo)), 2)
    expect(
        "unknown corpus or case: skills/nope" in capsys.readouterr().err, "the name is in the error"
    )


def test_only_takes_a_corpus_or_one_case(tmp_path: Path) -> None:
    repo = make_repo(tmp_path / "repo")
    runner = runner_for(repo)
    argv = run_argv(repo, tmp_path / "o", "--only", "skills/alpha/S2", "--only", "agents/beta")
    expect_equal(da.main(argv, runner=runner), 0)
    prompts = [sorted(p.parent.name for p in root.rglob("prompt.md")) for root in runner.roots]
    expect_equal(prompts, [["S2"], ["S1"]])


def test_confirm_runs_only_the_cases_that_need_more_cold_runs(tmp_path: Path) -> None:
    repo, runs = saturated_run(tmp_path)
    da.main(report_argv(repo, runs, tmp_path / "r"))
    runner = runner_for(repo)
    argv = run_argv(repo, tmp_path / "o", "--confirm", str(tmp_path / "r" / "report.json"))
    expect_equal(da.main(argv, runner=runner), 0)
    expect_equal(len(runner.calls), 1)
    expect_equal(
        sorted(p.name for p in (runner.roots[0] / "evals/alpha").iterdir()),
        ["S1", "S2", "S3", "S4"],
    )


def test_an_empty_selection_never_reaches_the_runner(tmp_path: Path) -> None:
    repo, runs = saturated_run(tmp_path, repeats=3)
    da.main(report_argv(repo, runs, tmp_path / "r"))
    runner = runner_for(repo)
    argv = run_argv(repo, tmp_path / "o", "--confirm", str(tmp_path / "r" / "report.json"))
    expect_equal((da.main(argv, runner=runner), runner.calls), (2, []))


def test_an_output_inside_the_repository_is_refused(tmp_path: Path) -> None:
    repo = make_repo(tmp_path / "repo")
    build = runmod.cold_builder([], "skills")
    with pytest.raises(ValueError, match="outside the repository"):
        build(repo, repo / "evals" / "x")
    expect(not (repo / "evals" / "x").exists(), "nothing is written")


@pytest.mark.parametrize("field", ["modelOverride", "judgeModel", "claudeVersion", "startedAt"])
def test_malformed_host_text_never_reaches_a_report(tmp_path: Path, field: str) -> None:
    repo = make_repo(tmp_path / "repo")
    result = host_result({"alpha/S1": [host_run()]})
    holder = result["suite"] if field in result["suite"] else result
    holder[field] = "@org/team"
    runs = write_result(tmp_path / "a1", "skills", result)
    gh = FakeGh()
    argv = report_argv(repo, runs, tmp_path / "r", "--file-issue")
    expect_equal((da.main(argv, gh=gh), gh.calls), (2, []))


def test_the_issue_goes_to_the_audited_repository(tmp_path: Path) -> None:
    repo, runs = saturated_run(tmp_path)
    seen: list[Path] = []

    def gh(argv: Sequence[str]) -> str:
        seen.append(Path.cwd())
        return "[]" if argv[1] == "list" else ""

    before = Path.cwd()
    expect_equal(da.main(report_argv(repo, runs, tmp_path / "r", "--file-issue"), gh=gh), 0)
    expect_equal((set(seen), Path.cwd()), ({repo.resolve()}, before))


def test_confirm_rejects_a_report_with_a_broken_plan_row(tmp_path: Path) -> None:
    repo, runs = saturated_run(tmp_path)
    da.main(report_argv(repo, runs, tmp_path / "r"))
    report = read(tmp_path / "r")
    report["corpora"][0]["plan"] = [{}]
    (tmp_path / "x.json").write_text(json.dumps(report), encoding="utf-8")
    argv = run_argv(repo, tmp_path / "o", "--confirm", str(tmp_path / "x.json"))
    expect_equal(da.main(argv, runner=runner_for(repo)), 2)


def test_confirm_rejects_a_file_that_is_not_a_report(tmp_path: Path) -> None:
    repo = make_repo(tmp_path / "repo")
    (tmp_path / "x.json").write_text("{}", encoding="utf-8")
    argv = run_argv(repo, tmp_path / "o", "--confirm", str(tmp_path / "x.json"))
    expect_equal(da.main(argv, runner=runner_for(repo)), 2)


def test_report_publishes_rates_counts_and_the_plan(tmp_path: Path) -> None:
    repo, runs = saturated_run(tmp_path, repeats=3)
    argv = report_argv(repo, runs, tmp_path / "r", "--retired", "skills/alpha/S0")
    expect_equal(da.main(argv), 0)
    report = read(tmp_path / "r")
    rates = {r["corpus"]: (r["cases"], r["rate"], r["saturated"]) for r in report["corpora"]}
    expect_equal(rates, {"skills/alpha": (4, 1.0, True), "agents/beta": (1, 0.0, False)})
    expect_equal((report["model"], report["retired"]), (MODEL, ["skills/alpha/S0"]))
    text = (tmp_path / "r" / "report.md").read_text(encoding="utf-8")
    expect("| `S1` | harden | 3 of 3 |" in text, "the plan row is in the report")
    expect("| Cases retired | 1 |" in text, "the retired count is in the report")


def test_a_case_that_needs_a_scaffold_is_left_out_and_named(tmp_path: Path) -> None:
    repo, runs = saturated_run(tmp_path)
    (repo / core.TREES["skills"] / "alpha/S4/case.yaml").write_text("context: {}\n", "utf-8")
    expect_equal(da.main(report_argv(repo, runs, tmp_path / "r")), 0)
    report = read(tmp_path / "r")
    alpha = next(row for row in report["corpora"] if row["corpus"] == "skills/alpha")
    expect_equal((alpha["cases"], report["left_out"]), (3, ["skills/alpha/S4"]))
    text = (tmp_path / "r/report.md").read_text(encoding="utf-8")
    expect("- `skills/alpha/S4`" in text, "the report names the case")


def test_report_refuses_runs_of_two_models(tmp_path: Path) -> None:
    repo, runs = saturated_run(tmp_path)
    other = write_result(tmp_path / "a2", "skills", host_result({}, model="claude-other-1"))
    argv = report_argv(repo, runs, tmp_path / "r")
    argv.insert(argv.index(str(runs)), str(other))
    expect_equal(da.main(argv), 2)


@pytest.mark.parametrize(
    ("reason", "shown"), [("cost ceiling", "cost ceiling"), ("@org\n[x](www.y)", "?org??x??www?y?")]
)
def test_a_partial_run_is_named_and_exits_one(tmp_path: Path, reason: str, shown: str) -> None:
    repo = make_repo(tmp_path / "repo")
    result = host_result({"alpha/S1": [host_run()]}, partial=True, partialReason=reason)
    runs = write_result(tmp_path / "a1", "skills", result)
    expect_equal(da.main(report_argv(repo, runs, tmp_path / "r")), 1)
    text = (tmp_path / "r" / "report.md").read_text(encoding="utf-8")
    expect(f"INCOMPLETE: {shown}" in text, "the report says it is partial")


def test_a_case_without_a_score_exits_one_and_is_counted(tmp_path: Path) -> None:
    repo = make_repo(tmp_path / "repo", skills=2)
    result = host_result({"alpha/S1": [host_run(error="host error")]})
    runs = write_result(tmp_path / "a1", "skills", result)
    expect_equal(da.main(report_argv(repo, runs, tmp_path / "r")), 1)
    expected = ["3 active cases have no first-try score"]
    expect_equal(read(tmp_path / "r")["incomplete"], expected)


def test_one_run_directory_without_a_result_is_a_config_error(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    repo, runs = saturated_run(tmp_path)
    argv = report_argv(repo, runs, tmp_path / "r")
    argv.insert(argv.index(str(runs)), str(tmp_path / "typo"))
    expect_equal(da.main(argv), 2)
    expect("typo" in capsys.readouterr().err, "the error names the directory")


@pytest.mark.parametrize(
    "body", ["{}", '{"corpora": []}', '{"corpora": {}}', '{"corpora": [{"corpus": "a"}]}']
)
def test_a_previous_file_that_is_not_a_report_is_a_config_error(tmp_path: Path, body: str) -> None:
    repo, runs = saturated_run(tmp_path)
    (tmp_path / "x.json").write_text(body, encoding="utf-8")
    extra = ("--previous", str(tmp_path / "x.json"), "--file-issue")
    gh = FakeGh()
    expect_equal(da.main(report_argv(repo, runs, tmp_path / "r", *extra), gh=gh), 2)
    expect_equal(gh.calls, [])


@pytest.mark.parametrize(
    "change", [("--retired", "alpha/S1"), ("--retired", "alpha/S9"), ("--hardened", "alpha/S9")]
)
def test_a_change_that_does_not_match_the_trees_is_a_config_error(
    tmp_path: Path, change: tuple[str, str]
) -> None:
    repo, runs = saturated_run(tmp_path)
    argv = report_argv(repo, runs, tmp_path / "r", change[0], f"skills/{change[1]}")
    expect_equal(da.main(argv), 2)


def test_a_second_run_completes_a_pass_that_stopped_early(tmp_path: Path) -> None:
    repo = make_repo(tmp_path / "repo", skills=2)
    early = host_result({"alpha/S1": [host_run()]}, partial=True, partialReason="cost ceiling")
    runs = write_result(tmp_path / "a1", "skills", early)
    rest = write_result(tmp_path / "a2", "skills", host_result({"alpha/S2": [host_run()]}))
    write_result(tmp_path / "a2", "agents", host_result({"beta/S1": [host_run()]}))
    argv = report_argv(repo, runs, tmp_path / "r")
    argv.insert(argv.index(str(runs)), str(rest))
    expect_equal((da.main(argv), read(tmp_path / "r")["incomplete"]), (0, []))


def test_a_run_directory_given_twice_is_a_config_error(tmp_path: Path) -> None:
    repo, runs = saturated_run(tmp_path)
    argv = report_argv(repo, runs, tmp_path / "r")
    argv.insert(argv.index(str(runs)), str(runs))
    expect_equal(da.main(argv), 2)


def test_an_incomplete_audit_files_no_issue(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    repo = make_repo(tmp_path / "repo", skills=2)
    result = host_result({"alpha/S1": [host_run()]})
    runs = write_result(tmp_path / "a1", "skills", result)
    gh = FakeGh()
    argv = report_argv(repo, runs, tmp_path / "r", "--file-issue")
    expect_equal((da.main(argv, gh=gh), gh.calls), (1, []))
    expect("the audit is incomplete" in capsys.readouterr().out, "the reason is printed")


def test_file_issue_files_one_follow_up_with_the_plan(tmp_path: Path) -> None:
    repo, runs = saturated_run(tmp_path)
    gh = FakeGh(milestones="v0.9.0\nv0.10.0\nBacklog\n")
    expect_equal(da.main(report_argv(repo, runs, tmp_path / "r", "--file-issue"), gh=gh), 0)
    created = gh.created()
    expect_equal(len(created), 1)
    expect(f"{rep.TITLE_PREFIX}{MODEL}" in created[0], "the title names the model")
    expect_equal(created[0][-2:], ["--milestone", "v0.10.0"])
    body = (tmp_path / "r" / "issue.md").read_text(encoding="utf-8")
    expect("skills/alpha: 4 of 4 (100.0%)" in body, "the crossing corpus is in the body")
    expect("agents/beta" not in body, "a corpus under the line is not in the body")


def test_no_second_issue_for_a_model_or_a_corpus_that_was_saturated_before(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    repo, runs = saturated_run(tmp_path)
    seen = FakeGh(json.dumps([{"title": f"{rep.TITLE_PREFIX}{MODEL}"}]))
    da.main(report_argv(repo, runs, tmp_path / "r", "--file-issue"), gh=seen)
    expect_equal(seen.created(), [])
    expect("add there: skills/alpha" in capsys.readouterr().out, "the unfiled corpus is named")
    again = FakeGh()
    previous = ("--previous", str(tmp_path / "r" / "report.json"), "--file-issue")
    da.main(report_argv(repo, runs, tmp_path / "r2", *previous), gh=again)
    expect_equal(again.calls, [])


def test_an_unreadable_issue_list_exits_three(tmp_path: Path) -> None:
    repo, runs = saturated_run(tmp_path)
    argv = report_argv(repo, runs, tmp_path / "r", "--file-issue")
    expect_equal(da.main(argv, gh=FakeGh("nope")), 3)
    full = json.dumps([{"title": str(i)} for i in range(rep.ISSUE_LIMIT)])
    expect_equal(da.main(argv, gh=FakeGh(full)), 3)


def test_run_gh_returns_stdout_or_raises_the_external_exit_code(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(rep, "run_command", lambda _argv, _timeout: RunResult(0, "out", ""))
    expect_equal(rep.run_gh(["issue", "list"]), "out")
    monkeypatch.setattr(rep, "run_command", lambda _argv, _timeout: RunResult(1, "", "HTTP 500"))
    with pytest.raises(core.AuditError, match="HTTP 500") as caught:
        rep.run_gh(["issue", "list"])
    expect_equal(caught.value.code, 3)


def test_load_result_rejects_a_list_and_bad_json(tmp_path: Path) -> None:
    for text in ("[]", "{"):
        (tmp_path / "r.json").write_text(text, encoding="utf-8")
        with pytest.raises(runmod.AuditError):
            runmod.load_result(tmp_path / "r.json")


def test_the_real_runner_loads_and_a_used_root_is_refused(tmp_path: Path) -> None:
    runner = runmod.load_skills_runner(REPO)
    expect_equal(runner.EXIT_CONFIG, 2)
    with pytest.raises(runmod.AuditError):
        runmod.load_skills_runner(tmp_path)
    (tmp_path / "w" / "root").mkdir(parents=True)
    with pytest.raises(ValueError, match="pass a new --out"):
        runmod.cold_builder([], "skills")(REPO, tmp_path / "w")
