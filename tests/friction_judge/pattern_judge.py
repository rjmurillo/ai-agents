"""A harness that runs whole judge cycles for one pattern against a fake GitHub."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from types import SimpleNamespace
from typing import TYPE_CHECKING, NamedTuple

from scripts.factory import loop_queue
from scripts.factory.loop_config import load_blueprint
from scripts.factory.loop_core import DEFAULT_BLUEPRINT
from scripts.friction_judge import cycle, recurrence, scorers, sources
from scripts.friction_judge.github_io import REPO_ROOT
from scripts.friction_judge.sources import iso_z
from tests.friction_judge.fake_github import CONFIG, ledger_issue
from tests.lib.expectations import expect_equal

if TYPE_CHECKING:
    from pathlib import Path

    import pytest

    from scripts.friction_judge.schema import CycleRecord, FilingPlan, SampleRow, Verdict

LOOP = load_blueprint(DEFAULT_BLUEPRINT)["config"]
SCORER = CONFIG["scorers"][0]
RUBRIC = REPO_ROOT / SCORER["rubric"]
LATE = "late-cheap-check"
KEY = recurrence.pattern_key(SCORER["name"], LATE)
ISSUE = 1000
FIRST_CYCLE = datetime(2026, 12, 20, tzinfo=UTC)
STEP = timedelta(hours=6)
SAMPLE_TOKENS = 10


class Scored(NamedTuple):
    """One session that a cycle scores.

    ``pattern`` is ``none`` for a pass and ``insufficient_evidence`` for no judgment.
    ``hours`` is the length of the span before the scan, and 0 for a session with work
    only in its subagents.
    """

    session: str
    pattern: str = scorers.NO_PATTERN
    hours: int = 1


def make_verdict(row: Scored) -> Verdict:
    labels = {
        scorers.NO_PATTERN: "highly_efficient",
        scorers.INSUFFICIENT: scorers.INSUFFICIENT,
    }
    label = labels.get(row.pattern, "mostly_inefficient")
    passed = row.pattern in labels
    return {
        "session_id": row.session,
        "scorer": SCORER["name"],
        "label": label,
        "score": scorers.label_scores(RUBRIC)[label],
        "reason": "three fix-test cycles",
        "waste_source": "none" if passed else "rework",
        "stage": "implementer",
        "count": 2,
        "fixable_cause": "run ruff before the push",
        "pattern": scorers.NO_PATTERN if passed else row.pattern,
        "incident": f"late lint in {row.session}",
    }


def _sample(row: Scored, moment: datetime) -> SampleRow:
    return {
        "session_id": row.session,
        "thread": None,
        "why_sampled": "random",
        "first_seen": iso_z(moment - timedelta(hours=row.hours)) if row.hours else "",
        "last_seen": iso_z(moment - timedelta(minutes=5)),
        "session_tokens": SAMPLE_TOKENS * row.hours,
        "condensed": f"{row.session}.txt",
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
            self.patch.setattr(sources, name, lambda *_: empty)
        samples = [_sample(row, moment) for row in rows]
        self.patch.setattr(scorers, "write_samples", lambda *_: samples)
        run_dir = cycle.prepare_run_dir(self.root / f"run-{self.cycles}")
        cycle.scan(CONFIG, self.gh, run_dir, moment, {})
        return run_dir

    def file(self, run_dir: Path, *, dry_run: bool = False) -> FilingPlan:
        return cycle.file_findings(
            CONFIG, self.gh, run_dir, dry_run=dry_run, duplicates={}, file_anyway=set()
        )

    def run(self, *rows: Scored) -> CycleRecord:
        run_dir = self.scan(list(rows))
        cycle.ingest(CONFIG, run_dir, [make_verdict(row) for row in rows])
        self.file(run_dir)
        return cycle.record(CONFIG, self.gh, run_dir, scan_tokens=1, now=self.now)

    def status(self, number: int = ISSUE) -> tuple[int | None, int | None, str]:
        parsed = loop_queue.parse_finding(self.gh.issues[number]["body"], LOOP["judge_format"])
        expect_equal(parsed.problems, [])
        state = loop_queue.classify_finding(parsed, LOOP)
        return parsed.failed_runs, parsed.total_runs, state


def run_cycles(factory: Judge, late: int, passed: int, per_cycle: int = 4) -> None:
    # Failing sessions first, ``per_cycle`` sessions in each cycle, as the live cap allows.
    rows = [Scored(f"bad{i}", LATE) for i in range(late)]
    rows += [Scored(f"good{i}") for i in range(passed)]
    for start in range(0, len(rows), per_cycle):
        factory.run(*rows[start : start + per_cycle])
