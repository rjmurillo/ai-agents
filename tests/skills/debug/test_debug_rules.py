"""The debug gate rules: flake arithmetic and pooling of runs."""

from __future__ import annotations

import importlib.util
from pathlib import Path
from typing import Any

import pytest

SCRIPTS = Path(__file__).resolve().parents[3] / "src" / "claude" / "skills" / "debug" / "scripts"
_spec = importlib.util.spec_from_file_location("debug_skill_rules", SCRIPTS / "debug_rules.py")
assert _spec is not None and _spec.loader is not None
rules = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(rules)


def run(seq: int, kind: str, count: int, hits: int, tree: str = "red", **extra: Any) -> dict:
    codes = [1] * hits + [0] * (count - hits)
    base = {
        "id": f"R{seq}", "seq": seq, "as": kind, "argv": ["t"], "cwd": "/w", "timeout": 300.0,
        "count": count,
        "hits": hits, "exit_codes": codes, "code": {"a.py": tree}, "manual": False,
    }  # fmt: skip
    return base | extra


def proven(*after: dict, before: dict | None = None) -> dict:
    return {
        "runs": [before or run(1, "before", 20, 5), run(3, "experiment", 1, 1), *after],
        "hypotheses": [{"id": "H1", "seq": 2, "verdict": "confirmed", "run": "R3"}],
        "cause": {"seq": 4, "claim": "c", "hypothesis": "H1", "evidence": ["a:1"]},
        "fix": {"seq": 5, "outside_tree": None},
        "ignored": [],
    }


@pytest.mark.parametrize(
    ("hits", "attempts", "needed"), [(3, 3, 1), (1, 2, 5), (5, 20, 11), (1, 100, 299)]
)
def test_runs_needed_keeps_luck_under_five_percent(hits: int, attempts: int, needed: int) -> None:
    assert rules.runs_needed(hits, attempts) == needed
    rate = hits / attempts
    assert (1 - rate) ** needed <= 0.05
    if needed > 1:
        assert (1 - rate) ** (needed - 1) > 0.05


@pytest.mark.parametrize(("hits", "attempts"), [(0, 5), (0, 0)])
def test_a_symptom_never_seen_has_no_clearing_run_count(hits: int, attempts: int) -> None:
    with pytest.raises(ValueError, match="never observed"):
        rules.runs_needed(hits, attempts)


def test_too_few_clean_runs_of_a_flake_are_a_gap() -> None:
    gaps = rules.done_gaps(proven(run(6, "after", 10, 0, "green")), {"a.py": "green"})
    assert gaps == ["10 clean run(s) can be luck at this failure rate: 11 are needed"]


def test_clean_runs_of_one_tree_add_up() -> None:
    runs = [run(6, "after", 6, 0, "green"), run(7, "after", 5, 0, "green")]
    assert rules.done_gaps(proven(*runs), {"a.py": "green"}) == []


def test_a_clean_rerun_cannot_hide_a_red_run_of_the_same_tree() -> None:
    runs = [run(6, "after", 20, 1, "green"), run(7, "after", 20, 0, "green")]
    assert "the symptom still shows after the fix" in rules.done_gaps(
        proven(*runs), {"a.py": "green"}
    )


def test_a_red_run_of_an_earlier_attempt_does_not_count_against_a_later_tree() -> None:
    runs = [run(6, "after", 20, 4, "try-1"), run(7, "after", 20, 0, "try-2")]
    assert rules.done_gaps(proven(*runs), {"a.py": "try-2"}) == []


def test_the_failure_rate_pools_every_before_run_of_the_check() -> None:
    record = proven(run(6, "after", 11, 0, "green"), before=run(1, "before", 3, 3))
    record["runs"].insert(1, run(2, "before", 17, 2))
    assert rules.done_gaps(record, {"a.py": "green"}) == []
    assert sum(r["count"] for r in rules.reproduction(record)) == 20


def test_a_green_run_from_before_the_fix_does_not_verify_it() -> None:
    record = proven(run(6, "after", 20, 0, "green"))
    record["fix"]["seq"] = 9
    assert any("did not run again" in gap for gap in rules.done_gaps(record, {"a.py": "green"}))


def test_the_same_command_in_another_folder_is_another_check() -> None:
    record = proven(run(6, "after", 20, 0, "green", cwd="/elsewhere"))
    assert any("same command, folder" in gap for gap in rules.done_gaps(record, {"a.py": "green"}))


def test_another_timeout_is_another_check() -> None:
    record = proven(run(6, "after", 20, 0, "green", timeout=5.0))
    assert any("folder, and timeout" in gap for gap in rules.done_gaps(record, {"a.py": "green"}))


def test_a_second_fix_entry_cannot_erase_a_red_run_of_the_same_code() -> None:
    record = proven(run(6, "after", 20, 1, "green"), run(9, "after", 20, 0, "green"))
    record["fix"]["seq"] = 8
    assert "the symptom still shows after the fix" in rules.done_gaps(record, {"a.py": "green"})


def test_a_later_edit_reopens_the_gate() -> None:
    record = proven(run(6, "after", 20, 0, "green"))
    assert rules.done_gaps(record, {"a.py": "green"}) == []
    assert any(
        "changed after the last green" in gap for gap in rules.done_gaps(record, {"a.py": "edited"})
    )


def test_before_runs_on_other_code_do_not_dilute_the_failure_rate() -> None:
    record = proven(run(6, "after", 1, 0, "green"), before=run(2, "before", 5, 5))
    record["runs"].insert(0, run(1, "before", 100, 0, "older"))
    assert rules.done_gaps(record, {"a.py": "green"}) == []


@pytest.mark.parametrize(
    ("change", "attested"),
    [({}, False), ({"manual": True}, True), ({"code": None}, True)],
)
def test_attested_marks_what_the_script_did_not_see(change: dict, attested: bool) -> None:
    record = proven(run(6, "after", 20, 0, "green", **change))
    assert rules.is_attested(record, "done") is attested


def test_an_unused_typed_run_does_not_lower_the_verdict() -> None:
    typed = run(7, "experiment", 1, 0, manual=True)
    record = proven(run(6, "after", 20, 0, "green"), typed)
    assert rules.is_attested(record, "done") is False
    record["cause"]["evidence"].append("run:R7")
    assert rules.is_attested(record, "done") is True


def test_a_file_the_check_wrote_later_is_not_the_fix() -> None:
    after = run(6, "after", 20, 0, code={"a.py": "red", "ok.stamp": "2"})
    record = proven(after, before=run(1, "before", 20, 5, code={"a.py": "red", "ok.stamp": "1"}))
    record["ignored"] = ["ok.stamp"]
    gaps = rules.done_gaps(record, {"a.py": "red", "ok.stamp": "3"})
    assert len(gaps) == 1
    assert gaps[0].startswith("no file changed")
    assert "ok.stamp" in gaps[0]


def test_an_environment_fix_counts_only_the_runs_after_it_and_is_attested() -> None:
    record = proven(run(6, "after", 20, 9), run(8, "after", 20, 0))
    record["fix"] = {"seq": 7, "outside_tree": "removed the flag file"}
    assert rules.done_gaps(record, {"a.py": "red"}) == []
    assert rules.is_attested(record, "done") is True
