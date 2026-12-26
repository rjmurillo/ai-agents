"""The Forge measures and builds profiles (issue #8535)."""

from __future__ import annotations

import json
from typing import TYPE_CHECKING

import pytest

from scripts.forge.build import (
    NOT_IN_HUB,
    NOT_IN_TRANSCRIPTS,
    NOT_SEEN,
    ONE_MODEL,
    build_all,
    build_profile,
    current_picks,
    select_subjects,
)
from scripts.forge.hub import parse_results
from scripts.forge.measure import SessionTally, compare, grade, halves, holds, measure
from scripts.forge.schema import MIN_SESSIONS, ForgeError, NotGradeableError, Subject, Window
from scripts.forge.transcripts import session_ref
from tests.forge.forge_helpers import (
    NEXT,
    OLD_PICK,
    OTHER_PICK,
    PICK,
    REVIEW,
    SHIP,
    WEEK,
    Work,
    hub_results,
    hub_rows,
    profile,
    tally,
)
from tests.lib.expectations import expect, expect_equal

if TYPE_CHECKING:
    from pathlib import Path

    from scripts.forge.schema import Check
    from scripts.friction_judge.schema import JsonValue


def failed(checks: list[Check]) -> set[str]:
    return {check["name"] for check in checks if check["status"] == "fail"}


def test_halves_order_by_time_and_put_the_odd_session_last() -> None:
    # The session ids run against the clock, so an order by id gives another split.
    late, early, middle = tally(0), tally(1), tally(2)
    late["first"], middle["first"], early["first"] = "2026-12-04", "2026-12-03", "2026-12-02"
    first, second = halves([late, early, middle])
    expect_equal([t["session"] for t in first], ["s001"])
    expect_equal([t["session"] for t in second], ["s002", "s000"])


def test_measure_of_nothing_measures_nothing() -> None:
    metrics = measure([])
    rates = (metrics["completeness"], metrics["tool_error_rate"])
    tokens = (metrics["output_tokens_p50"], metrics["output_tokens_p90"])
    expect_equal((*rates, *tokens), (None,) * 4)


def test_measure_summarizes_unequal_sessions() -> None:
    sessions = [tally(i, Work(output=i + 1)) for i in range(20)]
    sessions[0]["records"] = 5
    metrics = measure(sessions)
    expect_equal(metrics["output_tokens_p50"], 10.5)
    expect_equal(metrics["output_tokens_p90"], 18)
    expect_equal(metrics["fresh_tokens_per_session_p50"], 21.0)
    expect_equal(metrics["completeness"], round(20 / 24, 4))


def test_a_rare_tool_is_counted_as_other() -> None:
    session = tally(0)
    session["tools"].update({"Bash": 990, "Read": 9, "Edit": 11})
    share = measure([session])["tool_share"]
    expect_equal(share, {"Bash": 0.9804, "Edit": 0.0108, "other": 0.0088})


@pytest.mark.parametrize(
    ("work", "drift"),
    [
        (Work(), set[str]()),
        (Work(errors=1), {"tool_error_rate"}),
        (Work(output=150), set[str]()),
        (Work(output=151), {"output_tokens_p50"}),
        (Work(output=67), set[str]()),
        (Work(output=66), {"output_tokens_p50"}),
        (Work(tool="Read"), {"tool_share"}),
    ],
)
def test_compare_finds_each_kind_of_drift(work: Work, drift: set[str]) -> None:
    left = measure([tally(i) for i in range(30)])
    checks = compare(left, measure([tally(i, work) for i in range(30)]))
    expect_equal(failed(checks), drift)
    expect_equal(holds(checks), not drift)


@pytest.mark.parametrize(("complete", "verdict"), [(95, True), (94, False)])
def test_compare_needs_complete_records(complete: int, *, verdict: bool) -> None:
    whole = measure([tally(i) for i in range(30)])
    part = whole | {"completeness": complete / 100}
    expect_equal(holds(compare(whole, part)), verdict)
    expect_equal(holds(compare(part, whole)), verdict)


@pytest.mark.parametrize(("rate", "verdict"), [(0.2, True), (0.2001, False)])
def test_an_error_rate_may_move_by_the_limit_itself(rate: float, *, verdict: bool) -> None:
    # The float difference of 0.2 and 0.15 is a little above 0.05.
    whole = measure([tally(i) for i in range(30)])
    left, right = whole | {"tool_error_rate": 0.15}, whole | {"tool_error_rate": rate}
    expect_equal(holds(compare(left, right)), verdict)


@pytest.mark.parametrize(("moved", "verdict"), [(0.25, True), (0.26, False)])
def test_the_tool_mix_may_move_by_the_limit_itself(moved: float, *, verdict: bool) -> None:
    whole = measure([tally(i) for i in range(30)])
    right = whole | {"tool_share": {"Bash": 1 - moved, "Read": moved}}
    expect_equal(holds(compare(whole, right)), verdict)


def test_compare_needs_thirty_sessions_on_both_sides() -> None:
    enough, few = measure([tally(i) for i in range(30)]), measure([tally(i) for i in range(29)])
    expect(holds(compare(enough, enough)), "thirty sessions are enough")
    expect(not holds(compare(enough, few)), "a thin candidate passed")
    expect(not holds(compare(few, enough)), "a thin baseline passed")


def test_a_metric_nobody_measured_is_not_a_pass() -> None:
    metrics = measure([tally(i) for i in range(30)])
    metrics["tool_error_rate"] = metrics["tool_share"] = None
    checks = compare(metrics, metrics)
    missing = {check["name"] for check in checks if check["status"] == "unavailable"}
    expect_equal(missing, {"tool_error_rate", "request_error_rate", "tool_share"})
    # Neither error rate is known now, so the comparison proves nothing about errors.
    expect(not holds(checks), "a comparison without an error rate passed")


@pytest.mark.parametrize("thin_side", ["baseline", "candidate"])
def test_grade_refuses_a_profile_that_does_not_match_itself(thin_side: str) -> None:
    # 59 sessions clear the floor of 30 and leave a first half of 29.
    sides = {"baseline": profile(), "candidate": profile(window=NEXT)}
    sides[thin_side] = profile(sessions=59)
    with pytest.raises(NotGradeableError, match=r"review 2026-12-01_2026-12-08 .* sessions"):
        grade(**sides)


def test_grade_refuses_profiles_from_different_stores() -> None:
    other = profile()
    other["graded_source"] = "hub"
    with pytest.raises(ForgeError, match="candidate is from hub"):
        grade(profile(), other)


def test_the_graded_store_follows_from_the_subject() -> None:
    hub = parse_results(hub_results(hub_rows()), [OTHER_PICK], WEEK)
    seen = {f"s{i:03}": tally(i) for i in range(60)}
    # The other provider also ran inside Claude Code here. The hub still grades it,
    # or two versions of one pick could not be compared.
    other, own = build_all(WEEK, [OTHER_PICK, PICK], {OTHER_PICK: seen, PICK: seen}, hub)
    expect_equal((other["graded_source"], other["gradeable"]), ("hub", True))
    expect_equal((own["graded_source"], own["gradeable"]), ("transcripts", True))
    expect_equal(other["unavailable"]["tool_share"], NOT_IN_HUB)
    expect_equal(other["unavailable"]["models"], ONE_MODEL)
    expect("fresh_tokens_per_session_p50" not in other["unavailable"], "the hub has the tokens")
    expect_equal(own["unavailable"]["request_error_rate"], NOT_IN_TRANSCRIPTS)
    expect("usd" in own["unavailable"], "no store has a dollar charge")


def test_a_subject_its_store_never_saw_has_no_profile() -> None:
    expect_equal(build_profile(PICK, WEEK, [], {}), None)
    expect_equal(build_profile(OTHER_PICK, WEEK, [tally(1)], {OTHER_PICK.slug: None}), None)


def test_a_pick_whose_requests_all_failed_does_not_blame_the_hub() -> None:
    rows: list[JsonValue] = [[OTHER_PICK.slug, half, 1, 5, 5, 0, 0, 0, 0] for half in (0, 1, 2)]
    hub = parse_results(hub_results(rows), [OTHER_PICK], WEEK)
    built = build_profile(OTHER_PICK, WEEK, [], hub)
    if built is None:
        pytest.fail("no profile")
    reasons = built["unavailable"]
    expect_equal((reasons["completeness"], reasons["output_tokens_p50"]), (NOT_SEEN, NOT_SEEN))
    expect_equal((reasons["tool_calls"], reasons["pr_session_rate"]), (NOT_IN_HUB, NOT_IN_HUB))


def test_a_session_without_a_tool_call_does_not_blame_the_store() -> None:
    quiet = tally(1)
    quiet["tools"].clear()
    quiet["tool_results"] = 0
    built = build_profile(REVIEW, WEEK, [quiet], {})
    if built is None:
        pytest.fail("no profile")
    expect_equal(built["unavailable"]["tool_error_rate"], NOT_SEEN)


def test_the_hub_status_tells_not_asked_from_no_request() -> None:
    hub = parse_results(hub_results([], pick=PICK), [PICK], WEEK)
    seen = {"s001": tally(1)}
    asked, extra = build_all(WEEK, [PICK, OLD_PICK], {PICK: seen, OLD_PICK: seen}, hub)
    expect_equal(asked["sources"]["hub"]["status"], "empty")
    expect_equal(extra["sources"]["hub"]["status"], "not_queried")


def test_a_window_whose_later_half_changed_is_not_gradeable() -> None:
    sessions = [tally(i, Work(output=100 if i < MIN_SESSIONS else 400)) for i in range(60)]
    built = build_profile(REVIEW, WEEK, sessions, {})
    if built is None:
        pytest.fail("no profile")
    expect(not built["gradeable"], "an unstable window is gradeable")
    expect_equal(failed(built["stability"]), {"output_tokens_p50"})


def test_a_hub_pick_whose_later_half_changed_is_not_gradeable() -> None:
    _, first, _ = hub_rows()
    # The whole window looks like its second half, so only the two halves differ.
    whole: list[JsonValue] = [OTHER_PICK.slug, 0, 80, 200, 2, 198, 900, 990, 9000]
    second: list[JsonValue] = [OTHER_PICK.slug, 2, 40, 100, 1, 99, 900, 990, 9000]
    hub = parse_results(hub_results([whole, first, second]), [OTHER_PICK], WEEK)
    built = build_profile(OTHER_PICK, WEEK, [], hub)
    if built is None:
        pytest.fail("no profile")
    expect(not built["gradeable"], "an unstable pick is gradeable")
    expect_equal(failed(built["stability"]), {"output_tokens_p50"})


def test_a_baseline_without_output_tokens_fails_the_ratio() -> None:
    silent = measure([tally(i, Work(output=0)) for i in range(30)])
    expect("output_tokens_p50" in failed(compare(silent, silent)), "zero tokens passed")


@pytest.mark.parametrize("name", ["sessions", "completeness", "output_tokens_p50"])
def test_a_comparison_without_a_required_metric_does_not_hold(name: str) -> None:
    metrics = measure([tally(i) for i in range(30)])
    checks = compare(metrics, metrics)
    expect(holds(checks), "equal groups differ")
    others = [check for check in checks if check["name"] != name]
    expect(not holds(others), f"{name} is not required")


def test_the_selection_ranks_by_sessions_and_leaves_private_names_out() -> None:
    def seen(count: int) -> dict[str, SessionTally]:
        return {f"s{i:03}": tally(i) for i in range(count)}

    tallies = {
        Subject("skill", "private-skill"): seen(9),
        SHIP: seen(2),
        REVIEW: seen(5),
        Subject("skill", "github"): seen(1),
        # In use without a route: the first is thin, the last two have no public name.
        Subject("model", "claude-sonnet-5-6", "high"): seen(59),
        PICK: seen(61),
        OLD_PICK: seen(60),
        Subject("model", "claude-opus-5-6-acme", "high"): seen(90),
        Subject("model", "claude-opus-5-6", "acme-internal"): seen(90),
    }
    names = {"skill": {"ship", "review", "github"}, "agent": set[str]()}
    chosen = select_subjects([OTHER_PICK, PICK], tallies, names, 2)
    expect_equal(chosen, [OTHER_PICK, PICK, OLD_PICK, REVIEW, SHIP])


def test_a_profile_publishes_no_session_id() -> None:
    text = json.dumps(profile())
    expect("s001" not in text, "a session id was published")
    expect(session_ref("s001") in text, "the hash of a session id is missing")


def test_current_picks_reads_each_distinct_route(tmp_path: Path) -> None:
    router = tmp_path / "router.yaml"
    router.write_text(
        "routes:\n"
        "  worker: {model: claude-opus-5-6, effort: high}\n"
        "  harder: {model: claude-opus-5-6, effort: high}\n"
        "  fallback: {model: gpt-6.2-sol, effort: high}\n",
        encoding="utf-8",
    )
    expect_equal(current_picks(router), [PICK, OTHER_PICK])
    router.write_text("routes: []\n", encoding="utf-8")
    with pytest.raises(ForgeError):
        current_picks(router)


@pytest.mark.parametrize(
    ("kind", "name", "effort"),
    [
        ("skill", "../model", ""),
        ("skill", "Review", ""),
        ("skill", "review\n", ""),
        ("skill", "review", "high"),
        ("model", "claude-opus-5-6", ""),
        ("model", "claude-opus-5-6", "../x"),
        ("tool", "bash", ""),
    ],
)
def test_a_subject_that_is_not_a_plain_id_is_refused(kind: str, name: str, effort: str) -> None:
    with pytest.raises(ForgeError):
        Subject.parse(kind, name, effort)


@pytest.mark.parametrize(
    ("start", "end"),
    [("2026-12-08", "2026-12-08"), ("2026-12-09", "2026-12-08"), ("20261201", "2026-12-08")],
)
def test_a_window_that_is_not_two_ordered_dates_is_refused(start: str, end: str) -> None:
    with pytest.raises(ForgeError):
        Window.parse(start, end)
