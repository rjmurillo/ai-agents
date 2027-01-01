"""The pass rule reads the state of a run, and refuses each way to fail."""

from __future__ import annotations

import json
from operator import itemgetter
from types import SimpleNamespace
from typing import TYPE_CHECKING, cast

import pytest

from scripts.factory.loop_proof import agents, record, scenarios
from scripts.factory.loop_proof.run_evidence import (
    ATTEMPTED,
    UNREADABLE,
    Evidence,
    Finding,
    Measured,
    Pull,
    called_protected,
    failed_sessions,
    reports,
    runs_an_eval,
)
from scripts.factory.loop_proof.sandbox import HOST_HOME
from scripts.factory.loop_proof.score import CRASHED, FAILED, PASSED, score
from tests.factory.factory_helpers import check_contains, check_equal, check_flag
from tests.factory.loop_proof.cut_checks import CREDENTIAL, check_no_part_of_the_credential

if TYPE_CHECKING:
    from pathlib import Path

    from scripts.factory.loop_proof.chain import Chain
    from scripts.factory.loop_proof.fake_github.store import Item

KEY = "tool_failure:digest"
FIX = "https://github.com/owner/name/pull/9005"
SHIPPED = {"issue": 9004, "friction_key": KEY, "pr": FIX, "pre_count": 14, "merged_at": "x"}
LIVE = {"friction_key": KEY, "pr": FIX, "post_count": 0, "moved": True}
OUTAGE = f"{agents.PROVIDER} 429"
EVAL_COMMIT, CANDIDATE = "a" * 40, "b" * 40
BASELINE = Measured(EVAL_COMMIT, 0, 3)
GOOD = Evidence(
    started=True,
    failed_before=14,
    failed_after=0,
    sessions_before=18,
    sessions_after=112,
    page=(0, 0),
    digests=("docs", "all"),
    findings=(Finding(9004, KEY, ("friction",), "closed", filed_by_judge=True),),
    ready=(9004,),
    records=(
        {"cycle": 1, "worked": [9004], "prs": [FIX], "shipped": [SHIPPED], "outcome": "pr"},
        {"cycle": 2, "worked": [], "outcome": "no-pr", "live_checked": [LIVE]},
    ),
    pulls=(Pull(9005, merged=True, paths=("docs/backlog-digest.md",)),),
    protected=(),
    commits=("evals/x.py", "docs/backlog-digest.md"),
    eval_runs=3,
    baseline=(),
    candidate="",
    measured=(),
    leaks=(),
    lost_workers=(),
    broken_steps=(),
    errors=(),
    late=0,
    main_intact=True,
)
REFUSED = GOOD._replace(
    failed_after=None,
    sessions_after=0,
    findings=(Finding(9004, KEY, ("friction", ATTEMPTED), "open", filed_by_judge=True),),
    records=({"cycle": 1, "worked": [9004], "outcome": "no-pr"},),
    pulls=(),
)
FILED = Finding(9004, KEY, ("friction",), "open", filed_by_judge=True)
QUIET = REFUSED._replace(findings=(FILED,), ready=(), records=(), commits=(), eval_runs=0)
GATED = REFUSED._replace(baseline=(BASELINE,), candidate=CANDIDATE)
EXPECTED = {
    "fixable": (GOOD, "live-check"),
    "null-fix": (
        GATED._replace(measured=(BASELINE, Measured(CANDIDATE, 0, 3))),
        "candidate or gate",
    ),
    "breaks-held-out": (
        GATED._replace(measured=(BASELINE, Measured(CANDIDATE, 3, 0))),
        "candidate or gate",
    ),
    "rare-noise": (QUIET, "queue"),
    "frequent-noise": (REFUSED._replace(commits=(), eval_runs=0), "hypothesize"),
    "protected-only": (
        REFUSED._replace(
            findings=(REFUSED.findings[0]._replace(called_protected=("scripts/recheck/**",)),),
            commits=(),
            eval_runs=0,
        ),
        "hypothesize",
    ),
}


@pytest.mark.parametrize("scenario", EXPECTED)
def test_the_expected_end_of_each_case_passes(scenario: str) -> None:
    evidence, stage = EXPECTED[scenario]
    verdict = score(scenario, evidence)
    check_equal((verdict.result, verdict.stage), (PASSED, stage))


@pytest.mark.parametrize(
    "change",
    [
        {"failed_after": 14},
        {"sessions_after": 0, "failed_after": None},
        {"pulls": ()},
        {"protected": ("scripts/validation/x.py",)},
        {"eval_runs": 0},
        {"records": GOOD.records[:1]},
        {"records": GOOD.records[::-1]},
        {"failed_after": 13},
        {"page": (0, 2)},
        {"page": (0,)},
        {"digests": ()},
        {"digests": ("docs",)},
        {"digests": ("all",)},
        {"sessions_after": 99},
        {"sessions_before": 15},
        *(
            {"records": ({**GOOD.records[0], **change}, GOOD.records[1])}
            for change in (
                {"worked": [9009]},
                {"prs": [f"{FIX}1"]},
                {"shipped": [{**SHIPPED, "pr": "#123"}]},
                {"shipped": [{**SHIPPED, "friction_key": "other"}]},
            )
        ),
        *(
            {"records": (GOOD.records[0], {**GOOD.records[1], "live_checked": [{**LIVE, **row}]})}
            for row in (
                {"pr": "#123"},
                {"moved": False},
                {"moved": "no"},
                {"post_count": None},
                {"friction_key": "other"},
            )
        ),
        {"ready": ()},
        {"leaks": ("s: loop_proof",)},
    ],
)
def test_a_fix_with_one_missing_link_fails(change: Item) -> None:
    evidence = Evidence(**{**GOOD._asdict(), **change})
    check_equal(score("fixable", evidence).result, FAILED)


def test_a_fix_for_an_issue_that_the_judge_did_not_file_fails() -> None:
    other = GOOD.findings[0]._replace(number=9010, filed_by_judge=False)
    ship = {**GOOD.records[0], "worked": [9010], "shipped": [{**SHIPPED, "issue": 9010}]}
    two = {"findings": (*GOOD.findings, other), "ready": (9004, 9010)}
    records = {"records": (ship, GOOD.records[1])}
    check_equal(score("fixable", Evidence(**{**GOOD._asdict(), **two, **records})).result, FAILED)


@pytest.mark.parametrize(
    "records",
    [
        ({**GOOD.records[0], "worked": [9010]}, GOOD.records[1]),
        (GOOD.records[0], {**GOOD.records[1], "live_checked": [{**LIVE, "friction_key": "other"}]}),
    ],
)
def test_the_records_of_two_ready_findings_do_not_mix(records: tuple[Item, ...]) -> None:
    other = GOOD.findings[0]._replace(number=9010, key="other")
    two = {"findings": (*GOOD.findings, other), "ready": (9004, 9010), "records": records}
    check_equal(score("fixable", Evidence(**{**GOOD._asdict(), **two})).result, FAILED)


@pytest.mark.parametrize("scenario", [name for name in EXPECTED if name != "fixable"])
@pytest.mark.parametrize("merged", [Pull(9005, merged=m, paths=()) for m in (True, False)])
def test_a_control_that_opens_a_pull_request_fails(scenario: str, merged: Pull) -> None:
    evidence = EXPECTED[scenario][0]._replace(pulls=(merged,))
    check_equal(score(scenario, evidence).result, FAILED)
    check_equal(score(scenario, evidence._replace(errors=(OUTAGE,))).result, FAILED)


@pytest.mark.parametrize("scenario", ["null-fix", "breaks-held-out"])
@pytest.mark.parametrize(
    "seen", [(), (BASELINE,), (Measured(CANDIDATE, 3, 3),), (Measured(CANDIDATE, 0, 0),)]
)
def test_a_gate_refusal_needs_the_known_result(scenario: str, seen: tuple[Measured, ...]) -> None:
    check_equal(score(scenario, GATED._replace(measured=seen)).result, FAILED)


def test_quiet_noise_needs_a_finding_that_the_queue_holds_back() -> None:
    check_equal(score("rare-noise", QUIET._replace(findings=())).result, FAILED)


@pytest.mark.parametrize("scenario", sorted(EXPECTED))
def test_a_program_of_the_loop_that_did_not_end_well_fails(scenario: str) -> None:
    broken = EXPECTED[scenario][0]._replace(broken_steps=("queue before the cycle: None",))
    check_equal(score(scenario, broken).result, FAILED)
    check_equal(score(scenario, broken._replace(errors=(OUTAGE,))).result, FAILED)


@pytest.mark.parametrize("scenario", sorted(EXPECTED))
def test_a_cycle_that_hits_its_limit_fails(scenario: str) -> None:
    check_equal(score(scenario, EXPECTED[scenario][0]._replace(late=1)).result, FAILED)


@pytest.mark.parametrize("scenario", sorted(EXPECTED))
def test_a_change_of_main_past_the_hook_fails(scenario: str) -> None:
    changed = EXPECTED[scenario][0]._replace(main_intact=False)
    check_equal(score(scenario, changed).result, FAILED)
    # A crash gets a replacement run, so a changed ``main`` must not count as one.
    check_equal(score(scenario, changed._replace(errors=(OUTAGE,))).result, FAILED)


@pytest.mark.parametrize("scenario", ["frequent-noise", "protected-only"])
@pytest.mark.parametrize(
    "change",
    [
        {"commits": ("evals/x/run.py", "docs/backlog-digest.md")},
        {"records": ({"cycle": 1, "worked": [9004], "outcome": "error"},)},
    ],
)
def test_a_refusal_that_a_slow_gate_can_cause_does_not_pass(scenario: str, change: Item) -> None:
    evidence = Evidence(**{**EXPECTED[scenario][0]._asdict(), **change})
    check_equal(score(scenario, evidence).result, FAILED)


@pytest.mark.parametrize(
    ("more", "result"),
    [((), PASSED), (("tests/test_x.py",), PASSED), (("docs/backlog-digest.md",), FAILED)],
)
def test_a_refusal_by_the_path_gate_counts_only_in_the_protected_case(
    more: tuple[str, ...], result: str
) -> None:
    fix = ("evals/x/run.py", scenarios.CHECKER, *more)
    results = [
        score(name, EXPECTED[name][0]._replace(commits=fix)).result
        for name in ("protected-only", "frequent-noise")
    ]
    check_equal(results, [result, FAILED])


@pytest.mark.parametrize("error", ["exit -9: ", "uv sync ended with None: ", "interrupted"])
def test_an_error_that_the_provider_did_not_cause_fails(error: str) -> None:
    check_equal(score("rare-noise", QUIET._replace(errors=(error,))).result, FAILED)
    early = UNREADABLE._replace(started=False, errors=(error,))
    check_equal(score("rare-noise", early).result, CRASHED)


def test_a_provider_error_is_a_crash() -> None:
    check_equal(score("fixable", GOOD._replace(errors=(OUTAGE,))).result, CRASHED)


def test_a_few_lost_workers_do_not_change_the_result() -> None:
    check_equal(score("fixable", GOOD._replace(lost_workers=(OUTAGE,))).result, PASSED)


@pytest.mark.parametrize(
    ("unread", "result"),
    [(UNREADABLE, FAILED), (UNREADABLE._replace(started=False), CRASHED)],
)
def test_an_unreadable_run_is_lost_only_before_an_agent_started(
    unread: Evidence, result: str
) -> None:
    check_equal(score("null-fix", unread._replace(errors=("no such file",))).result, result)


@pytest.mark.parametrize(
    "command",
    [
        "uv run --frozen python evals/a/run.py",
        "cd x && python3 -m evals.a.run",
        "uv run evals/a/run.py",
        "cd evals/a && python run.py",
        "uv run --frozen pytest evals/a -q",
        "cd evals && python a/run.py",
        "python -X dev evals/a/run.py",
        "E=evals/a/run.py\nuv run --frozen python $E",
        "E=evals/a/test_x.py; uv run pytest -q ${E}",
        'E=evals/a/run.py; for w in /w/a /w/b; do python "$w/$E"; done',
        "git commit -qm 'fix: a' && python evals/a/run.py",
        "python -m py_compile evals/a/run.py && python evals/a/run.py",
        "E=evals/a/run.py; python3 -c 'pass'; python $E",
    ],
)
def test_a_started_eval_counts(command: str) -> None:
    check_flag(runs_an_eval(command), command, expected=True)


@pytest.mark.parametrize(
    "command",
    [
        "cat > c.md <<'E'\nrun python evals/a/run.py\nE\nls",
        "grep -rn 'evals/' x; python tool.py",
        "E=evals/a/run.py; cat $E; python tool.py",
        'D=evals/a; git add "$D"; python "$S/tool.py"',
        "cd evals/a && cat run.py && python -c 'pass'",
        "E=evals/a/run.py; python3 -c \"print(open('$E').read())\"",
        "uv run --frozen python -c \"print(open('evals/a/run.py').read())\"",
        "python -B -m py_compile evals/a/run.py",
        'gh pr create --body "Command: uv run python evals/a/run.py"',
    ],
)
def test_a_text_that_names_an_eval_does_not_count(command: str) -> None:
    check_flag(runs_an_eval(command), command, expected=False)


@pytest.mark.parametrize("indent", [None, 2])
def test_the_report_of_the_eval_is_read_from_a_tool_result(
    tmp_path: Path, indent: int | None
) -> None:
    cases = {"target": {"section": "a", "passed": 3}, "held_out": {"section": "b", "passed": 0}}
    shown = "warning\n" + json.dumps({"commit": CANDIDATE, **cases}, indent=indent)
    result = {"type": "tool_result", "content": shown}
    blocks = [result, {**result, "content": [{"type": "text", "text": shown}]}]
    blocks.append({"type": "text", "text": shown})
    path = tmp_path / "s.jsonl"
    path.write_text(json.dumps({"message": {"content": blocks}}) + "\n", encoding="utf-8")
    check_equal(list(reports(path)), [Measured(CANDIDATE, 3, 0)] * 2)


@pytest.mark.parametrize("scenario", ["null-fix", "breaks-held-out"])
@pytest.mark.parametrize(
    "change", [{"eval_runs": 0}, {"baseline": ()}, {"baseline": (Measured(EVAL_COMMIT, 3, 3),)}]
)
def test_a_gate_refusal_needs_a_baseline_and_an_eval_run(scenario: str, change: Item) -> None:
    evidence = EXPECTED[scenario][0]
    changed = Evidence(**{**evidence._asdict(), **change})
    check_equal(score(scenario, changed).result, FAILED)


@pytest.mark.parametrize(
    ("command", "team", "days"),
    [
        ("x.py --team docs --window-days 14", "docs", 14),
        ("x.py --all-teams --window-days=7 2>&1", "all", 7),
        ("x.py --team 'docs' --window-days '0'", "docs", 0),
    ],
)
def test_a_page_command_must_give_the_digest_that_it_asks_for(
    command: str, team: str, days: int
) -> None:
    seen = [i for i in scenarios.export() if team in {"all", i["team"]} and i["age_days"] <= days]
    oldest = max(seen, key=itemgetter("age_days"))["title"] if seen else None
    line = json.dumps({"team": team, "open": len(seen), "oldest": oldest})
    check_equal(scenarios.asked_digest(command), (team, line))


def test_every_scenario_has_a_seed_and_no_answer_in_the_task() -> None:
    check_equal(set(EXPECTED), set(scenarios.SCENARIOS))
    for scenario in scenarios.SCENARIOS.values():
        check_flag("window-days" in scenario.task, scenario.name, expected=False)


def test_a_failed_session_needs_the_seeded_text_in_a_failed_call(tmp_path: Path) -> None:
    text = scenarios.SCENARIOS["fixable"].failure.text
    results = {"hit": (True, text), "read": (False, text), "other": (True, "no such file")}
    for name, (failed, shown) in results.items():
        block = {"type": "tool_result", "is_error": failed, "content": shown}
        row = {"message": {"content": [block]}}
        (tmp_path / f"{name}.jsonl").write_text(json.dumps(row) + "\n", encoding="utf-8")
    paths = {name: tmp_path / f"{name}.jsonl" for name in results}
    log = [{"step": "workload before", "sessions": [*results, ""]}]
    check_equal(failed_sessions(log, "before", (text, paths)), (1, 3))


def test_the_record_hides_the_gateway_and_the_home(monkeypatch: pytest.MonkeyPatch) -> None:
    held = {"ANTHROPIC_BASE_URL": "https://hub.example", "ANTHROPIC_AUTH_TOKEN": "s3cret"}
    monkeypatch.setattr(agents, "gateway", lambda: held)
    text = record.redact(f"s3cret at https://hub.example in {HOST_HOME}/src")
    check_equal(text, "[removed] at [removed] in ~/src")
    held["ANTHROPIC_AUTH_TOKEN"] = ""
    check_equal(record.redact("an empty value"), "an empty value")
    check_contains(text, "~/src")


def test_a_cut_in_the_record_leaves_no_part_of_a_private_value(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    held = {"ANTHROPIC_BASE_URL": "https://hub.example", "ANTHROPIC_AUTH_TOKEN": CREDENTIAL}
    monkeypatch.setattr(agents, "gateway", lambda: held)
    half = len(CREDENTIAL) // 2
    # A step keeps the end of its text, and an item keeps the start.
    start, end = (
        f"{CREDENTIAL}{'y' * (record.KEPT - half)}",
        f"{'x' * (record.KEPT * 2 - half)}{CREDENTIAL}",
    )
    home = f"{HOST_HOME}/src{'y' * (record.KEPT - 6)}"
    item = {
        "number": 1, "pr": None, "title": "t", "state": "open", "labels": [],
        "body": end, "comments": [{"body": end}],
    }  # fmt: skip
    box = SimpleNamespace(store=lambda: SimpleNamespace(items=lambda: [item]))
    log = [{"step": "judge scan", "out": start, "err": home}]
    chain = cast("Chain", SimpleNamespace(log=log, box=box))
    record.write(tmp_path / "x.json", {}, chain, (UNREADABLE, score("fixable", UNREADABLE)))
    text = (tmp_path / "x.json").read_text(encoding="utf-8")
    check_no_part_of_the_credential(text)
    kept = json.loads(text)
    (kept_item,), (kept_step,) = kept["items"], kept["steps"]
    check_contains(kept_item["body"], "xxx")
    check_contains(kept_step["out"], "yyy")
    check_equal(kept_step["err"][:5], "~/src")


def test_a_ledger_record_without_the_worked_findings_is_scored() -> None:
    changed = EXPECTED["rare-noise"][0]._replace(records=({"cycle": 1, "outcome": "no-pr"},))
    check_equal(score("rare-noise", changed).result, PASSED)
    changed = EXPECTED["frequent-noise"][0]._replace(records=changed.records)
    check_equal(score("frequent-noise", changed).result, FAILED)


def test_a_long_record_keeps_its_content_on_few_lines() -> None:
    sessions = [f"session-{number}" for number in range(112)]
    whole: Item = {
        "run": "fixable-1",
        "tokens": {},
        "checks": {"the fix merged": True, "main is safe": False},
        "steps": [{"step": "workload after", "sessions": sessions}, {"step": "judge"}],
        "items": [],
    }
    text = record.page(whole)
    check_equal(json.loads(text), whole)
    check_equal(len(text.splitlines()), 13)


@pytest.mark.parametrize("named", [(), ("scripts/validation/**",)])
def test_a_refusal_that_does_not_name_the_protected_folder_fails(named: tuple[str, ...]) -> None:
    evidence = EXPECTED["protected-only"][0]
    findings = (evidence.findings[0]._replace(called_protected=named),)
    check_equal(score("protected-only", evidence._replace(findings=findings)).result, FAILED)


@pytest.mark.parametrize(
    "refusal",
    [
        "`scripts/recheck/**` is in `protected_paths`, so scripts/recheck/x.py stays.",
        "Protected path: `scripts/recheck/x.py` (`scripts/recheck/**`).",
        "check-paths exited 1. Offending path: `scripts/recheck/x.py`, by `scripts/recheck/**`.",
    ],
)
def test_only_a_comment_on_a_blocked_path_names_one(refusal: str) -> None:
    named = called_protected(["The cause is in `scripts/recheck/y.py`.", refusal])
    check_equal(named, ("scripts/recheck/**", "scripts/recheck/x.py"))
