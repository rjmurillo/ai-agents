"""The judge reads a run history again until its reads agree: GitHub can leave runs out."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from typing import TYPE_CHECKING, override

from scripts.friction_judge import actions, sources
from tests.friction_judge.recount_host import WORKFLOW, RunsGitHub
from tests.lib.expectations import expect, expect_equal

if TYPE_CHECKING:
    from scripts.friction_judge.schema import RunRow

START = datetime(2026, 12, 16, tzinfo=UTC)


def _run(number: int, hours: int) -> RunRow:
    created = START + timedelta(hours=hours)
    return {
        "id": number,
        "name": "Python Tests",
        "workflow_path": WORKFLOW,
        "conclusion": "failure",
        "created_at": created.isoformat(),
        "updated_at": (created + timedelta(minutes=5)).isoformat(),
    }


ALL = [_run(number, number) for number in range(5)]
SHORT = ALL[2:4]


class Reads:
    """Give one prepared answer per read, and count the reads."""

    def __init__(self, *answers: list[RunRow]) -> None:
        self.answers = answers
        self.count = 0

    def __call__(self) -> actions.RunHistory:
        self.count += 1
        return actions.RunHistory(list(self.answers[self.count - 1]), capped=False)


def _ids(history: actions.RunHistory) -> list[int | str]:
    return [run["id"] for run in history.runs]


def test_three_equal_reads_are_enough() -> None:
    reads = Reads(ALL, ALL, ALL)
    expect_equal(_ids(actions.steady_history(reads, START)), [0, 1, 2, 3, 4])
    expect_equal(reads.count, actions.MIN_HISTORY_READS)


def test_an_incomplete_read_between_complete_ones_is_dropped() -> None:
    reads = Reads(ALL, SHORT, ALL)
    expect_equal(_ids(actions.steady_history(reads, START)), [0, 1, 2, 3, 4])
    expect_equal(reads.count, actions.MIN_HISTORY_READS)


def test_the_same_incomplete_answer_twice_does_not_win() -> None:
    reads = Reads(SHORT, SHORT, ALL, ALL)
    expect_equal(_ids(actions.steady_history(reads, START)), [0, 1, 2, 3, 4])
    expect_equal(reads.count, 4)


def test_a_run_that_ends_during_the_reads_is_in_the_result() -> None:
    reads = Reads(ALL[:4], ALL, ALL)
    expect_equal(_ids(actions.steady_history(reads, START)), [0, 1, 2, 3, 4])


def test_a_run_before_the_horizon_that_leaves_the_last_page_does_not_matter() -> None:
    old = _run(99, -48)
    reads = Reads([*ALL, old], ALL, ALL)
    expect_equal(reads.answers[0][-1]["id"], 99)
    expect_equal(_ids(actions.steady_history(reads, START)), [0, 1, 2, 3, 4])
    expect_equal(reads.count, actions.MIN_HISTORY_READS)


def test_a_run_from_before_the_window_that_ended_inside_it_is_compared() -> None:
    # A re-run keeps its first creation time, here before the paging horizon.
    late: RunRow = {**_run(98, -48), "updated_at": (START + timedelta(hours=1)).isoformat()}
    reads = Reads([*ALL, late], ALL, ALL, [*ALL, late])
    expect_equal(_ids(actions.steady_history(reads, START)), [0, 1, 2, 3, 4, 98])
    expect_equal(reads.count, 4)


def test_the_newest_complete_read_gives_the_conclusion() -> None:
    fixed: list[RunRow] = [{**ALL[0], "conclusion": "success"}, *ALL[1:]]
    history = actions.steady_history(Reads(ALL, ALL, fixed), START)
    expect_equal(history.runs[0]["conclusion"], "success")


def test_equal_reads_with_a_gap_do_not_settle() -> None:
    gap = actions.RunHistory(SHORT, capped=False, steady=False)
    history = actions.steady_history(lambda: gap, START)
    expect((history.runs, history.steady) == ([], False), "a gap is never a complete read")


def test_reads_that_never_agree_give_no_runs() -> None:
    reads = Reads(*([run] for run in [*ALL, _run(5, 5)]))
    history = actions.steady_history(reads, START)
    expect_equal(history.runs, [])
    expect(not history.steady, "a history that did not settle is not steady")
    expect_equal(reads.count, actions.MAX_HISTORY_READS)


def test_a_capped_read_with_a_gap_does_not_end_the_reads() -> None:
    answers = [
        actions.RunHistory(ALL, capped=True, steady=False),
        actions.RunHistory(ALL, capped=False),
        actions.RunHistory(ALL, capped=False),
    ]
    history = actions.steady_history(lambda: answers.pop(0), START)
    expect_equal((len(history.runs), history.capped, len(answers)), (5, False, 0))


def test_a_capped_read_is_not_repeated() -> None:
    capped = actions.RunHistory(ALL, capped=True)
    calls: list[int] = []

    def read() -> actions.RunHistory:
        calls.append(1)
        return capped

    expect(actions.steady_history(read, START) is capped, "the capped read comes back as it is")
    expect_equal(len(calls), 1)


class FlakyGitHub(RunsGitHub):
    """Leave other runs out of each read, as GitHub did on 2026-12-30."""

    def __init__(self, whole_from: int) -> None:
        super().__init__()
        self.whole_from = whole_from
        self.reads = 0

    @override
    def workflow_runs(
        self,
        *,
        branch: str,
        status: str,
        workflow: str | None = None,
        limit: int = 100,
        page: int = 1,
    ) -> list[RunRow]:
        rows = super().workflow_runs(
            branch=branch, status=status, workflow=workflow, limit=limit, page=page
        )
        self.reads += 1
        return rows if self.reads >= self.whole_from else rows[self.reads :: self.reads + 1]


def test_the_judge_counts_every_run_when_the_first_reads_miss_some() -> None:
    gh = FlakyGitHub(whole_from=3)
    gh.add_runs(START, "x.x.x.x.")
    runs, problem = sources.workflow_history(gh, START, "main", WORKFLOW)
    expect_equal((len(runs), problem), (8, ""))


def test_the_judge_reports_a_history_that_does_not_settle() -> None:
    gh = FlakyGitHub(whole_from=99)
    gh.add_runs(START, "x.x.x.x.")
    runs, problem = sources.workflow_history(gh, START, "main", WORKFLOW)
    expect_equal((runs, problem), ([], "repeated reads did not agree"))
