"""A pattern counts over cycles: from the scorer verdicts to the loop's queue status."""

from __future__ import annotations

import json
from collections import Counter
from datetime import UTC, datetime, timedelta
from types import SimpleNamespace
from typing import TYPE_CHECKING, NamedTuple, cast

import pytest

from scripts.factory import loop_queue
from scripts.factory.loop_config import load_blueprint
from scripts.factory.loop_core import DEFAULT_BLUEPRINT
from scripts.friction_judge import __main__ as judge
from scripts.friction_judge import cycle, ledger, recurrence, scorers
from scripts.friction_judge.filing_gate import FilingGateError
from scripts.friction_judge.findings import MAX_IDS, is_pattern_key, key_marker, read_findings
from scripts.friction_judge.github_io import REPO_ROOT, GitHubError
from scripts.friction_judge.sources import iso_z
from tests.friction_judge.fake_github import CONFIG, LEDGER_ISSUE, FakeGitHub, ledger_issue
from tests.lib.expectations import expect, expect_equal

if TYPE_CHECKING:
    from pathlib import Path

    from scripts.friction_judge.schema import (
        CommentRow,
        CycleRecord,
        FilingPlan,
        SampleRow,
        Verdict,
    )

LOOP = load_blueprint(DEFAULT_BLUEPRINT)["config"]
SCORER = CONFIG["scorers"][0]
RUBRIC = REPO_ROOT / SCORER["rubric"]
LATE = "late-cheap-check"
KEY = recurrence.pattern_key(SCORER["name"], LATE)
ISSUE = 1000
FIRST_CYCLE = datetime(2026, 12, 20, tzinfo=UTC)
STEP = timedelta(hours=6)
USAGE_EXIT = 2
EXTERNAL_EXIT = 3
SAMPLE_TOKENS = 10


class Scored(NamedTuple):
    """One session that a cycle scores: its id and its pattern, ``none`` for a pass."""

    session: str
    pattern: str = scorers.NO_PATTERN


def _verdict(row: Scored) -> Verdict:
    label = "highly_efficient" if row.pattern == scorers.NO_PATTERN else "mostly_inefficient"
    return {
        "session_id": row.session,
        "scorer": SCORER["name"],
        "label": label,
        "score": scorers.label_scores(RUBRIC)[label],
        "reason": "three fix-test cycles",
        "waste_source": "none" if row.pattern == scorers.NO_PATTERN else "rework",
        "stage": "implementer",
        "count": 2,
        "fixable_cause": "run ruff before the push",
        "pattern": row.pattern,
        "incident": f"late lint in {row.session}",
    }


def _sample(session: str, moment: datetime) -> SampleRow:
    return {
        "session_id": session,
        "thread": None,
        "why_sampled": "random",
        "first_seen": iso_z(moment - timedelta(hours=1)),
        "last_seen": iso_z(moment - timedelta(minutes=5)),
        "session_tokens": SAMPLE_TOKENS,
        "condensed": f"{session}.txt",
        "scorer": SCORER["name"],
        "rubric": SCORER["rubric"],
        "model": SCORER["model"],
    }


class Judge:
    """Runs whole cycles, 6 hours apart, against one fake GitHub."""

    def __init__(self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
        self.root = tmp_path
        self.patch = monkeypatch
        self.gh = ledger_issue()
        self.cycles = 0

    @property
    def now(self) -> datetime:
        return FIRST_CYCLE + self.cycles * STEP

    def scan(self, rows: list[Scored]) -> Path:
        self.cycles += 1
        moment = self.now
        empty = SimpleNamespace(findings=[], state="ok", files=[], sessions_read=0)
        for name in ("read_hub", "read_actions", "read_transcripts"):
            self.patch.setattr(cycle.sources, name, lambda *_: empty)
        samples = [_sample(row.session, moment) for row in rows]
        self.patch.setattr(cycle.scorers, "write_samples", lambda *_: samples)
        run_dir = cycle.prepare_run_dir(self.root / f"run-{self.cycles}")
        cycle.scan(CONFIG, self.gh, run_dir, moment, {})
        return run_dir

    def file(self, run_dir: Path, *, dry_run: bool = False) -> FilingPlan:
        return cycle.file_findings(
            CONFIG, self.gh, run_dir, dry_run=dry_run, duplicates={}, file_anyway=set()
        )

    def run(self, *rows: Scored) -> CycleRecord:
        run_dir = self.scan(list(rows))
        cycle.ingest(CONFIG, run_dir, [_verdict(row) for row in rows])
        self.file(run_dir)
        return cycle.record(CONFIG, self.gh, run_dir, scan_tokens=1, now=self.now)

    def status(self, number: int = ISSUE) -> tuple[int | None, int | None, str]:
        parsed = loop_queue.parse_finding(self.gh.issues[number]["body"], LOOP["judge_format"])
        expect_equal(parsed.problems, [])
        state = loop_queue.classify_finding(parsed, LOOP)
        return parsed.failed_runs, parsed.total_runs, state


@pytest.fixture
def factory(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Judge:
    return Judge(tmp_path, monkeypatch)


def _cycles(factory: Judge, late: int, passed: int, per_cycle: int = 4) -> None:
    # Failing sessions first, ``per_cycle`` sessions in each cycle, as the live cap allows.
    rows = [Scored(f"bad{i}", LATE) for i in range(late)]
    rows += [Scored(f"good{i}") for i in range(passed)]
    for start in range(0, len(rows), per_cycle):
        factory.run(*rows[start : start + per_cycle])


def test_ten_failing_sessions_in_thirty_become_ready_on_the_count_path(factory: Judge) -> None:
    _cycles(factory, late=10, passed=20)
    expect_equal(factory.status(), (10, 30, "ready"))
    expect_equal(len(factory.gh.created), 1)


def test_nine_failing_sessions_in_thirty_stay_below_the_threshold(factory: Judge) -> None:
    _cycles(factory, late=9, passed=21)
    expect_equal(factory.status(), (9, 30, "below_threshold"))


def test_three_failing_sessions_in_five_become_ready_on_the_rate_path(factory: Judge) -> None:
    factory.run(Scored("a", LATE), Scored("b", LATE), Scored("c"), Scored("d"))
    expect_equal(factory.status(), (2, 4, "below_threshold"))
    factory.run(Scored("e", LATE))
    expect_equal(factory.status(), (3, 5, "ready"))


def test_a_later_pass_lowers_the_rate_of_the_open_issue(factory: Judge) -> None:
    factory.run(Scored("a", LATE), Scored("b", LATE), Scored("c", LATE), Scored("d"))
    factory.run(Scored("e"), Scored("f"), Scored("g"), Scored("h"))
    expect_equal(factory.status(), (3, 8, "below_threshold"))


def test_a_session_that_two_cycles_score_counts_once(factory: Judge) -> None:
    factory.run(Scored("a", LATE), Scored("b"))
    factory.run(Scored("a", LATE), Scored("b"))
    expect_equal(factory.status()[:2], (1, 2))


def test_two_verdicts_on_one_session_count_its_tokens_once(factory: Judge) -> None:
    run_dir = factory.scan([Scored("a")])
    verdicts = [_verdict(Scored("a", LATE)), _verdict(Scored("a", LATE))]
    cycle.ingest(CONFIG, run_dir, verdicts)
    [finding] = read_findings(run_dir / "findings.json")[0]
    expect_equal(finding.counts["session_tokens"], SAMPLE_TOKENS)
    expect_equal((finding.counts["failed_runs"], finding.counts["total_runs"]), (1, 1))


def test_other_never_adds_up_and_files_per_incident(factory: Judge) -> None:
    for name in "abcdefghijkl":
        factory.run(Scored(name, scorers.OTHER_PATTERN))
    expect_equal(len(factory.gh.created), 12)
    states = Counter(factory.status(int(i["number"])) for i in factory.gh.created)
    expect_equal(states, Counter({(1, 1, "below_threshold"): 12}))


def test_the_count_restarts_when_the_issue_closes(factory: Judge) -> None:
    _cycles(factory, late=10, passed=0)
    factory.gh.close(ISSUE, iso_z(factory.now))
    factory.run(Scored("good"))
    expect_equal(len(factory.gh.created), 1)
    factory.run(Scored("new", LATE))
    expect_equal(factory.status(ISSUE + 1), (1, 2, "below_threshold"))


def test_a_session_older_than_the_window_counts_on_neither_side(factory: Judge) -> None:
    factory.run(Scored("old", LATE), Scored("old-pass"))
    factory.cycles += CONFIG["window"]["recurrence_hours"] // 6
    factory.run(Scored("new", LATE))
    expect_equal(factory.status()[:2], (1, 1))


def test_an_attempted_issue_keeps_the_counts_from_before_the_fix(factory: Judge) -> None:
    factory.run(Scored("a", LATE))
    before = factory.gh.issues[ISSUE]["body"]
    factory.gh.issues[ISSUE]["labels"].append(LOOP["state_labels"]["attempted"])
    record = factory.run(Scored("b", LATE))
    expect_equal(factory.gh.issues[ISSUE]["body"], before)
    expect_equal(record["recurred"], [ISSUE])
    plan = json.loads((factory.root / "run-2" / "filing.json").read_text(encoding="utf-8"))
    expect_equal(plan["updated"], {})
    expect("friction:attempted" in plan["not_updated"][KEY], "the plan gives no reason")


def test_an_issue_that_starts_with_another_marker_is_not_overwritten(factory: Judge) -> None:
    body = f"{key_marker('actions:red:x')}\n{key_marker(KEY)}\n"
    factory.gh.issues[7] = {"title": "t", "labels": ["friction"], "body": body}
    factory.run(Scored("a", LATE))
    expect_equal(factory.gh.issues[7]["body"], body)
    expect_equal(factory.gh.created, [])


def test_a_dry_run_reports_the_update_and_writes_nothing(factory: Judge) -> None:
    factory.run(Scored("a", LATE))
    before = factory.gh.issues[ISSUE]["body"]
    run_dir = factory.scan([Scored("b", LATE)])
    cycle.ingest(CONFIG, run_dir, [_verdict(Scored("b", LATE))])
    plan = factory.file(run_dir, dry_run=True)
    expect_equal((plan["updated"], plan["filed"]), ({KEY: ISSUE}, {}))
    expect_equal((factory.gh.issues[ISSUE]["body"], factory.gh.edited), (before, []))


def test_file_and_ingest_can_run_again_without_a_second_count(factory: Judge) -> None:
    factory.run(Scored("a", LATE))
    run_dir = factory.scan([Scored("b", LATE)])
    for _ in range(2):
        cycle.ingest(CONFIG, run_dir, [_verdict(Scored("b", LATE))])
        factory.file(run_dir)
    expect_equal(factory.status()[:2], (2, 2))
    expect_equal(len(factory.gh.created), 1)


def test_the_issue_names_every_session_behind_the_failed_count(factory: Judge) -> None:
    count = MAX_IDS + 4
    _cycles(factory, late=count, passed=0)
    body = factory.gh.issues[ISSUE]["body"]
    missing = [i for i in range(count) if f"`bad{i}`" not in body]
    expect_equal(missing, [])
    report = _report(factory)
    expect_equal(report["failed_runs"], count)


def test_a_pattern_key_is_refused_as_a_runner_named_duplicate(factory: Judge) -> None:
    run_dir = factory.scan([Scored("a", LATE)])
    cycle.ingest(CONFIG, run_dir, [_verdict(Scored("a", LATE))])
    with pytest.raises(FilingGateError) as caught:
        cycle.file_findings(
            CONFIG, factory.gh, run_dir, dry_run=False, duplicates={KEY: 5}, file_anyway=set()
        )
    expect_equal(list(caught.value.problems), [KEY])
    expect_equal(factory.gh.created, [])


def test_records_without_scored_rows_and_forged_comments_add_nothing(factory: Judge) -> None:
    factory.run(Scored("a", LATE))
    [comment] = factory.gh.comments[LEDGER_ISSUE]
    old = json.loads(comment["body"].split("```json\n")[1].split("\n```")[0])
    del old["scored"], old["recurred"]
    forged: CommentRow = {"author": "someone", "body": comment["body"]}
    factory.gh.comments[LEDGER_ISSUE] = [
        {"author": "judge", "body": ledger.render_record(old)},
        forged,
    ]
    factory.run(Scored("b", LATE))
    expect_equal(factory.status()[:2], (1, 1))


def test_a_repeated_pattern_keeps_the_cadence(factory: Judge) -> None:
    for name in "abc":
        record = factory.run(Scored(name, LATE))
    expect_equal(record["new_filed"], [])
    expect_equal(record["decision"]["action"], "continue")
    for name in "de":
        record = factory.run(Scored(name))
    expect_equal(record["decision"]["action"], "lower_cadence")


def test_the_ledger_row_carries_no_secret_and_no_home_directory(factory: Judge) -> None:
    token = "ghp_" + "a" * 36
    verdict = _verdict(Scored("a", LATE))
    verdict["fixable_cause"] = f"stop /home/someone/x with {token}\nnow <!-- x"
    verdict["incident"] = f"/home/someone/x {token}"
    run_dir = factory.scan([Scored("a", LATE)])
    cycle.ingest(CONFIG, run_dir, [verdict])
    text = json.dumps(read_findings(run_dir / "findings.json")[1]["scored"])
    for leak in ("someone", token, token.lower(), "<!--", "\\n"):
        expect(leak not in text, f"the row holds {leak!r}: {text}")


def _report(factory: Judge, *period: str | int | None) -> dict[str, object]:
    window = cast("tuple[str | None, int | None]", period or (None, None))
    return cast(
        "dict[str, object]", recurrence.report(CONFIG, factory.gh, factory.now, KEY, window)
    )


def test_the_report_compares_two_periods_at_equal_size(factory: Judge) -> None:
    _cycles(factory, late=4, passed=4)
    merged = iso_z(factory.now)
    factory.run(Scored("x", LATE), Scored("y"), Scored("z"), Scored("w", LATE))
    factory.run(Scored("v", LATE))
    whole = _report(factory, merged, None)
    expect_equal((whole["failed_runs"], whole["total_runs"]), (3, 5))
    # Sessions first seen at the same time sort by id: w, x, y, z.
    first = _report(factory, merged, 3)
    expect_equal(
        (first["failed_sessions"], first["scored_sessions"]), (["w", "x"], ["w", "x", "y"])
    )


def test_the_report_agrees_with_the_issue(factory: Judge) -> None:
    _cycles(factory, late=3, passed=5)
    report = _report(factory)
    expect_equal((report["failed_runs"], report["total_runs"]), factory.status()[:2])


@pytest.mark.parametrize(
    ("args", "code"),
    [
        (["--key", KEY], 0),
        (["--key", KEY, "--since", "2026-12-20T02:00:00+02:00", "--sessions", "2"], 0),
        (["--key", "scorer:x:some-incident"], USAGE_EXIT),
        (["--key", KEY, "--sessions", "0"], USAGE_EXIT),
    ],
)
def test_recurrence_command_exit_codes(
    monkeypatch: pytest.MonkeyPatch, args: list[str], code: int
) -> None:
    gh = ledger_issue()
    monkeypatch.setattr(judge, "GitHub", lambda *_, **__: gh)
    expect_equal(judge.main(["recurrence", *args]), code)


def test_a_github_failure_stops_the_count(monkeypatch: pytest.MonkeyPatch) -> None:
    gh = FakeGitHub()
    gh.fail = True
    monkeypatch.setattr(judge, "GitHub", lambda *_, **__: gh)
    expect_equal(judge.main(["recurrence", "--key", KEY]), EXTERNAL_EXIT)


def test_scan_stops_when_the_closed_issues_cannot_be_read(
    factory: Judge, monkeypatch: pytest.MonkeyPatch
) -> None:
    def refuse(*_: object) -> dict[str, str]:
        message = "boom"
        raise GitHubError(message)

    monkeypatch.setattr(recurrence, "_restarts", refuse)
    with pytest.raises(cycle.CycleError, match="closed friction issues") as caught:
        factory.scan([])
    expect_equal(caught.value.code, EXTERNAL_EXIT)


@pytest.mark.parametrize("content", [None, '{"schema_version": 0}'])
def test_ingest_refuses_a_run_directory_from_another_judge(
    factory: Judge, content: str | None
) -> None:
    run_dir = factory.scan([Scored("a")])
    path = run_dir / recurrence.FILE_NAME
    if content is None:
        path.rename(run_dir / "moved.json")
    else:
        path.write_text(content, encoding="utf-8")
    with pytest.raises(cycle.CycleError, match="run scan again") as caught:
        cycle.ingest(CONFIG, run_dir, [])
    expect_equal(caught.value.code, USAGE_EXIT)


@pytest.mark.parametrize(
    ("row", "pattern"),
    [(Scored("a", LATE), "vibes"), (Scored("a", LATE), "none"), (Scored("a"), "vibes")],
)
def test_an_unknown_or_missing_pattern_is_refused(
    factory: Judge, row: Scored, pattern: str
) -> None:
    run_dir = factory.scan([row])
    verdict = _verdict(row)
    verdict["pattern"] = pattern
    with pytest.raises(cycle.CycleError, match="pattern"):
        cycle.ingest(CONFIG, run_dir, [verdict])


def test_every_rubric_pattern_gives_a_pattern_key() -> None:
    names = list(scorers.rubric_patterns(RUBRIC))
    expect(len(names) > 1, "the rubric names no patterns")
    bad = [n for n in names if not is_pattern_key(recurrence.pattern_key(SCORER["name"], n))]
    expect_equal(bad, [])


@pytest.mark.parametrize(
    "table",
    [
        "labels: []",
        "patterns: [{value: a}]",
        "patterns: [{value: Not A Slug, description: d, fix: f}]",
        "patterns: [{value: other, description: d, fix: f}]",
        "patterns: [{value: a, description: d, fix: f}, {value: a, description: d, fix: f}]",
    ],
)
def test_a_broken_pattern_table_is_refused(tmp_path: Path, table: str) -> None:
    rubric = tmp_path / "r.md"
    rubric.write_text(f"---\n{table}\n---\n", encoding="utf-8")
    with pytest.raises(ValueError, match="pattern"):
        scorers.rubric_patterns(rubric)
