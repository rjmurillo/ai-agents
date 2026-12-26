"""The debug gate rules: flake arithmetic and pooling of runs."""

from __future__ import annotations

import pytest

from tests.lib.expectations import expect, expect_equal
from tests.skills.debug.support import expect_in, load_script

LUCK = 0.05
Field = dict[str, str] | bool | float | str | None
rules = load_script("debug_rules")


def run(seq: int, kind: str, count: int, hits: int, tree: str = "red", **extra: Field) -> dict:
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
    ("hits", "attempts", "needed"), [(3, 3, 2), (1, 2, 5), (5, 20, 11), (1, 100, 299)]
)
def test_runs_needed_keeps_luck_under_five_percent(hits: int, attempts: int, needed: int) -> None:
    expect_equal(rules.runs_needed(hits, attempts), needed)
    # With only red runs the true rate is unknown, so take the one that makes luck most likely.
    rate, seen = hits / attempts, 1.0
    if hits == attempts:
        rate = hits / (hits + needed)
        seen = rate**hits
    expect(seen * (1 - rate) ** needed <= LUCK, "luck is still likely")


@pytest.mark.parametrize(("hits", "attempts"), [(0, 5), (0, 0)])
def test_a_symptom_never_seen_has_no_clearing_run_count(hits: int, attempts: int) -> None:
    with pytest.raises(ValueError, match="never observed"):
        rules.runs_needed(hits, attempts)


def test_too_few_clean_runs_of_a_flake_are_a_gap() -> None:
    gaps = rules.done_gaps(proven(run(6, "after", 10, 0, "green")), {"a.py": "green"})
    expect_equal(gaps, ["10 clean run(s) can be luck at this failure rate: 11 are needed"])


def test_clean_runs_of_one_tree_add_up() -> None:
    runs = [run(6, "after", 6, 0, "green"), run(7, "after", 5, 0, "green")]
    expect_equal(rules.done_gaps(proven(*runs), {"a.py": "green"}), [])


def test_a_clean_rerun_cannot_hide_a_red_run_of_the_same_tree() -> None:
    runs = [run(6, "after", 20, 1, "green"), run(7, "after", 20, 0, "green")]
    expect_in(
        "the symptom still shows after the fix", rules.done_gaps(proven(*runs), {"a.py": "green"})
    )


def test_a_red_run_of_an_earlier_attempt_does_not_count_against_a_later_tree() -> None:
    runs = [run(6, "after", 20, 4, "try-1"), run(7, "after", 20, 0, "try-2")]
    expect_equal(rules.done_gaps(proven(*runs), {"a.py": "try-2"}), [])


def test_the_failure_rate_pools_every_before_run_of_the_check() -> None:
    record = proven(run(6, "after", 11, 0, "green"), before=run(1, "before", 3, 3))
    record["runs"].insert(1, run(2, "before", 17, 2))
    expect_equal(rules.done_gaps(record, {"a.py": "green"}), [])
    expect_equal(sum(r["count"] for r in rules.reproduction(record)), 20)


def test_a_green_run_from_before_the_fix_does_not_verify_it() -> None:
    record = proven(run(6, "after", 20, 0, "green"))
    record["fix"]["seq"] = 9
    expect_in("did not run again", "\n".join(rules.done_gaps(record, {"a.py": "green"})))


def test_the_same_command_in_another_folder_is_another_check() -> None:
    record = proven(run(6, "after", 20, 0, "green", cwd="/elsewhere"))
    expect_in("same command, folder", "\n".join(rules.done_gaps(record, {"a.py": "green"})))


def test_another_timeout_is_another_check() -> None:
    record = proven(run(6, "after", 20, 0, "green", timeout=5.0))
    expect_in("folder, and timeout", "\n".join(rules.done_gaps(record, {"a.py": "green"})))


def test_a_second_fix_entry_cannot_erase_a_red_run_of_the_same_code() -> None:
    record = proven(run(6, "after", 20, 1, "green"), run(9, "after", 20, 0, "green"))
    record["fix"]["seq"] = 8
    expect_in("the symptom still shows after the fix", rules.done_gaps(record, {"a.py": "green"}))


def test_a_later_edit_reopens_the_gate() -> None:
    record = proven(run(6, "after", 20, 0, "green"))
    expect_equal(rules.done_gaps(record, {"a.py": "green"}), [])
    expect_in(
        "changed after the last green", "\n".join(rules.done_gaps(record, {"a.py": "edited"}))
    )


def test_before_runs_on_other_code_do_not_dilute_the_failure_rate() -> None:
    record = proven(run(6, "after", 2, 0, "green"), before=run(2, "before", 5, 5))
    record["runs"].insert(0, run(1, "before", 100, 0, "older"))
    expect_equal(rules.done_gaps(record, {"a.py": "green"}), [])


@pytest.mark.parametrize(
    ("change", "reasons"),
    [
        ({}, []),
        ({"manual": True}, ["R6 was observed, not run"]),
        ({"code": None}, ["no git repository, so an edit after the green run does not show"]),
    ],
)
def test_attested_names_what_the_script_did_not_see(change: dict, reasons: list[str]) -> None:
    record = proven(run(6, "after", 20, 0, "green", **change))
    expect_equal(rules.typed_steps(record, "done"), reasons)


def test_an_unused_typed_run_does_not_lower_the_verdict() -> None:
    typed = run(7, "experiment", 1, 0, manual=True)
    record = proven(run(6, "after", 20, 0, "green"), typed)
    expect_equal(rules.typed_steps(record, "done"), [])
    record["cause"]["evidence"].append("run:R7")
    expect_equal(rules.typed_steps(record, "done"), ["R7 was observed, not run"])


def test_a_file_the_check_wrote_later_is_not_the_fix() -> None:
    after = run(6, "after", 20, 0, code={"a.py": "red", "ok.stamp": "2"})
    record = proven(after, before=run(1, "before", 20, 5, code={"a.py": "red", "ok.stamp": "1"}))
    record["ignored"] = ["ok.stamp"]
    gaps = rules.done_gaps(record, {"a.py": "red", "ok.stamp": "2"})
    expect_equal(len(gaps), 1)
    expect_in("no file changed", gaps[0])
    expect_in("ok.stamp", gaps[0])


def test_an_environment_fix_counts_only_the_runs_after_it_and_is_attested() -> None:
    record = proven(run(6, "after", 20, 9), run(8, "after", 20, 0))
    record["fix"] = {"seq": 7, "outside_tree": "removed the flag file"}
    expect_equal(rules.done_gaps(record, {"a.py": "red"}), [])
    reasons = ["the fix is outside the tree: removed the flag file"]
    expect_equal(rules.typed_steps(record, "done"), reasons)


def test_a_flake_seen_after_the_fix_raises_the_bar_for_the_next_edit() -> None:
    always = run(1, "before", 3, 3)
    record = proven(run(6, "after", 3, 1, "try-1"), run(7, "after", 1, 0, "try-2"), before=always)
    gaps = rules.done_gaps(record, {"a.py": "try-2"})
    expect_equal(gaps, ["1 clean run(s) can be luck at this failure rate: 8 are needed"])


def test_changed_files_leave_out_what_the_check_writes() -> None:
    after = run(6, "after", 20, 0, code={"a.py": "green", "new.py": "x", "app.log": "2"})
    record = proven(after, before=run(1, "before", 20, 5, code={"a.py": "red", "gone.py": "x"}))
    record["ignored"] = ["app.log"]
    expect_equal(rules.changed_files(record), ["a.py", "gone.py", "new.py"])


def test_single_runs_of_one_code_show_a_flake_together() -> None:
    tries = [run(6, "after", 1, 0, "try-1"), run(7, "after", 1, 1, "try-1")]
    record = proven(*tries, run(8, "after", 1, 0, "try-2"), before=run(1, "before", 3, 3))
    gaps = rules.done_gaps(record, {"a.py": "try-2"})
    expect_equal(gaps, ["1 clean run(s) can be luck at this failure rate: 5 are needed"])


def test_an_edit_to_a_file_the_check_writes_reopens_the_gate() -> None:
    record = proven(run(6, "after", 20, 0, code={"a.py": "green", "app.sh": "1"}))
    record["ignored"] = ["app.sh"]
    expect_equal(rules.done_gaps(record, {"a.py": "green", "app.sh": "1"}), [])
    gaps = rules.done_gaps(record, {"a.py": "green", "app.sh": "2"})
    expect_equal(gaps, ["the code changed after the last green run (app.sh): run `after` again"])


@pytest.mark.parametrize("code", [{"a.py": "red"}, None])
def test_clean_runs_never_raise_their_own_bar(code: dict[str, str] | None) -> None:
    runs = [run(6, "after", 20, 2, code=code), run(9, "after", 29, 0, code=code)]
    record = proven(*runs, before=run(1, "before", 3, 3, code=code))
    record["fix"] = {"seq": 8, "outside_tree": "a service setting"}
    expect_equal(rules.done_gaps(record, code), [])
    record["runs"][-1]["count"] = 28
    expect_in("29 are needed", "\n".join(rules.done_gaps(record, code)))


def test_a_second_fix_outside_git_starts_a_new_trial() -> None:
    runs = [run(6, "after", 3, 3, code=None), run(9, "after", 3, 0, code=None)]
    record = proven(*runs, before=run(1, "before", 3, 3, code=None))
    record["fix"]["seq"] = 8
    expect_equal(rules.done_gaps(record, None), [])


def test_a_small_sample_on_other_code_does_not_lower_the_bar() -> None:
    record = proven(run(6, "after", 8, 0, "green"), before=run(1, "before", 30, 1, "older"))
    record["runs"].insert(1, run(2, "before", 3, 1))
    expect_in("89 are needed", "\n".join(rules.done_gaps(record, {"a.py": "green"})))


def test_recording_an_environment_fix_again_does_not_turn_a_steady_failure_into_a_flake() -> None:
    clean = [run(seq, "after", 3, 0) for seq in (7, 9, 11)]
    record = proven(run(6, "after", 3, 3), *clean, before=run(1, "before", 3, 3))
    record["fix"] = {"seq": 10, "outside_tree": "a flag file"}
    expect_equal(rules.done_gaps(record, {"a.py": "red"}), [])


@pytest.mark.parametrize(("typed", "gaps"), [(False, 1), (True, 0)])
def test_one_clean_run_does_not_clear_a_check_that_was_always_red(
    *, typed: bool, gaps: int
) -> None:
    red = run(1, "before", 1 if typed else 3, 1 if typed else 3, manual=typed)
    record = proven(run(6, "after", 1, 0, "green", manual=typed), before=red)
    expect_equal(len(rules.done_gaps(record, {"a.py": "green"})), gaps)
    record["runs"].append(run(7, "after", 1, 0, "green", manual=typed))
    expect_equal(rules.done_gaps(record, {"a.py": "green"}), [])


def test_a_later_typed_sighting_does_not_replace_the_reproduction() -> None:
    record = proven(run(6, "after", 20, 0, "green"))
    seen = run(2, "before", 1, 1, manual=True)
    record["runs"].insert(1, seen | {"argv": ["observe", "prod log"]})
    expect_equal(rules.done_gaps(record, {"a.py": "green"}), [])
    expect_equal(rules.typed_steps(record, "done"), [])


def test_a_typed_reproduction_names_the_look_that_is_missing() -> None:
    seen = run(1, "before", 1, 1, manual=True) | {"argv": ["observe", "Grafana 14:00"]}
    gaps = rules.done_gaps(proven(before=seen), {"a.py": "green"})
    expect_in("observe --as after --source 'Grafana 14:00'", "\n".join(gaps))
