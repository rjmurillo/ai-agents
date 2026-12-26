"""The Forge measures, builds, and stores profiles (issue #8535)."""

from __future__ import annotations

import json
from typing import TYPE_CHECKING, Any

import pytest

from scripts.forge.build import build_all, build_profile, current_picks
from scripts.forge.hub import parse_results
from scripts.forge.measure import SessionTally, compare, halves, holds, measure
from scripts.forge.schema import ForgeError, NotGradeableError, Subject, Window
from scripts.forge.store import Forge
from scripts.forge.transcripts import (
    session_ref,
)
from tests.forge.forge_helpers import (
    NEXT,
    OTHER_PICK,
    PICK,
    REVIEW,
    WEEK,
    hub_results,
    hub_rows,
    profile,
    tally,
)

if TYPE_CHECKING:
    from pathlib import Path


def test_halves_order_by_time_and_put_the_odd_session_last() -> None:
    first, second = halves([tally(2), tally(0), tally(1)])
    assert [t.session for t in first] == ["s000"]
    assert [t.session for t in second] == ["s001", "s002"]


def test_measure_of_nothing_measures_nothing() -> None:
    metrics = measure([])
    assert metrics["completeness"] is None
    assert metrics["output_tokens_p50"] is None
    assert metrics["tool_error_rate"] is None


@pytest.mark.parametrize(
    ("changes", "failed"),
    [
        ({}, set()),
        ({"errors": 1}, {"tool_error_rate"}),
        ({"output": 150}, set()),
        ({"output": 151}, {"output_tokens_p50"}),
        ({"output": 66}, {"output_tokens_p50"}),
        ({"tool": "Read"}, {"tool_share"}),
    ],
)
def test_compare_finds_each_kind_of_drift(changes: dict[str, Any], failed: set[str]) -> None:
    left = measure([tally(i) for i in range(30)])
    right = measure([tally(i, **changes) for i in range(30)])
    checks = compare(left, right)
    assert {c["name"] for c in checks if c["status"] == "fail"} == failed
    assert holds(checks) == (not failed)


def test_compare_needs_thirty_sessions_on_both_sides() -> None:
    enough, few = measure([tally(i) for i in range(30)]), measure([tally(i) for i in range(29)])
    assert holds(compare(enough, enough))
    assert not holds(compare(enough, few))
    assert not holds(compare(few, enough))


def test_a_metric_nobody_measured_is_not_a_pass() -> None:
    metrics = measure([tally(i) for i in range(30)])
    metrics["tool_error_rate"] = None
    checks = compare(metrics, metrics)
    assert {c["status"] for c in checks if c["name"] == "tool_error_rate"} == {"unavailable"}
    # Neither error rate is known now, so the comparison proves nothing about errors.
    assert not holds(checks)


def test_the_graded_store_follows_from_the_subject() -> None:
    hub = parse_results(hub_results(hub_rows()), [OTHER_PICK], WEEK)
    seen = [tally(i) for i in range(60)]
    # The other provider also ran inside Claude Code here. The hub still grades it,
    # or two versions of one pick could not be compared.
    other = build_profile(OTHER_PICK, WEEK, seen, hub)
    own = build_profile(PICK, WEEK, seen, hub)
    assert other is not None
    assert own is not None
    assert (other["graded_source"], other["gradeable"]) == ("hub", True)
    assert own["graded_source"] == "transcripts"
    assert other["unavailable"]["tool_share"]
    assert "usd" in own["unavailable"]


def test_a_subject_its_store_never_saw_has_no_profile() -> None:
    assert build_profile(PICK, WEEK, [], {}) is None
    assert build_profile(OTHER_PICK, WEEK, [tally(1)], {}) is None


def test_build_all_ranks_by_sessions_and_leaves_private_names_out() -> None:
    def seen(count: int) -> dict[str, SessionTally]:
        return {f"s{i:03}": tally(i) for i in range(count)}

    tallies = {
        Subject("skill", "private-skill"): seen(9),
        Subject("skill", "ship"): seen(2),
        REVIEW: seen(5),
        Subject("skill", "github"): seen(1),
    }
    names = {"skill": {"ship", "review", "github"}, "agent": set[str]()}
    built = build_all(WEEK, tallies, {}, [], names, 2)
    assert [p["name"] for p in built] == ["review", "ship"]


def test_a_profile_publishes_no_session_id() -> None:
    text = json.dumps(profile())
    assert "s001" not in text
    assert session_ref("s001") in text


def test_current_picks_reads_each_distinct_route(tmp_path: Path) -> None:
    router = tmp_path / "router.yaml"
    router.write_text(
        "routes:\n"
        "  worker: {model: claude-opus-5-6, effort: high}\n"
        "  harder: {model: claude-opus-5-6, effort: high}\n"
        "  fallback: {model: gpt-6.2-sol, effort: high}\n",
        encoding="utf-8",
    )
    assert current_picks(router) == [PICK, OTHER_PICK]
    router.write_text("routes: []\n", encoding="utf-8")
    with pytest.raises(ForgeError):
        current_picks(router)


def test_a_later_build_adds_a_version_and_leaves_the_old_bytes(tmp_path: Path) -> None:
    store = Forge(tmp_path)
    [old] = store.add([profile()])
    before = old.read_bytes()

    [new] = store.add([profile(window=NEXT, output=140)])

    assert old.read_bytes() == before
    assert store.versions(REVIEW) == [WEEK.version, NEXT.version]
    assert new != old


def test_a_stored_file_does_not_grow_a_line_per_session(tmp_path: Path) -> None:
    [path] = Forge(tmp_path).add([profile()])
    refs = profile()["sources"]["transcripts"]["session_refs"]
    text = path.read_text(encoding="utf-8")
    assert len(refs) == 60
    assert sum("sha256:" in line for line in text.splitlines()) == 2
    assert json.loads(text) == profile()


def test_the_same_build_twice_writes_nothing(tmp_path: Path) -> None:
    store = Forge(tmp_path)
    store.add([profile()])
    assert store.add([profile()]) == []


@pytest.mark.parametrize(
    "late",
    [
        {"window": WEEK, "output": 140},
        {"window": Window("2026-11-20", "2026-12-07")},
        {"window": Window("2026-12-02", "2026-12-08")},
    ],
)
def test_a_build_that_could_change_a_past_answer_is_refused_whole(
    tmp_path: Path, late: dict[str, Any]
) -> None:
    store = Forge(tmp_path)
    store.add([profile()])
    fresh = profile(Subject("skill", "ship"))
    with pytest.raises(ForgeError):
        store.add([fresh, profile(**late)])
    # The accepted half of the batch is not written either.
    assert store.subjects() == [REVIEW]


def test_an_edited_version_is_refused(tmp_path: Path) -> None:
    store = Forge(tmp_path)
    [path] = store.add([profile()])
    path.write_text(path.read_text(encoding="utf-8").replace('"sessions": 60', '"sessions": 61'))
    with pytest.raises(ForgeError, match="changed after"):
        store.load(REVIEW, WEEK.version)


def test_a_version_filed_under_another_name_is_refused(tmp_path: Path) -> None:
    store = Forge(tmp_path)
    [path] = store.add([profile()])
    moved = path.parent.with_name("ship")
    path.parent.rename(moved)
    with pytest.raises(ForgeError, match="changed after"):
        store.load(Subject("skill", "ship"), WEEK.version)


def test_an_unreadable_version_is_refused(tmp_path: Path) -> None:
    store = Forge(tmp_path)
    [path] = store.add([profile()])
    for text in ("{", "[]", "{}"):
        path.write_text(text, encoding="utf-8")
        with pytest.raises(ForgeError, match="unreadable"):
            store.load(REVIEW, WEEK.version)


@pytest.mark.parametrize(
    ("at", "version"),
    [
        ("2026-12-08", WEEK.version),
        ("2026-12-14", WEEK.version),
        ("2026-12-15", NEXT.version),
        ("2027-01-01", NEXT.version),
    ],
)
def test_the_baseline_at_a_date_never_reads_later_behavior(
    tmp_path: Path, at: str, version: str
) -> None:
    store = Forge(tmp_path)
    store.add([profile()])
    store.add([profile(window=NEXT)])
    assert store.baseline(REVIEW, at)["version"] == version


def test_a_date_before_the_first_version_has_no_baseline(tmp_path: Path) -> None:
    store = Forge(tmp_path)
    store.add([profile()])
    with pytest.raises(ForgeError, match="no baseline"):
        store.baseline(REVIEW, "2026-12-07")
    with pytest.raises(ForgeError, match="not a YYYY-MM-DD"):
        store.baseline(REVIEW, "yesterday")


def test_a_thin_baseline_is_refused_unless_the_caller_accepts_it(tmp_path: Path) -> None:
    thin = build_profile(REVIEW, WEEK, [tally(i) for i in range(59)], {})
    assert thin is not None
    store = Forge(tmp_path)
    store.add([thin])
    with pytest.raises(NotGradeableError, match="sessions"):
        store.baseline(REVIEW, "2026-12-08")
    kept = store.baseline(REVIEW, "2026-12-08", require_gradeable=False)
    assert kept["gradeable"] is False


@pytest.mark.parametrize(
    ("kind", "name", "effort"),
    [
        ("skill", "../model", ""),
        ("skill", "Review", ""),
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
