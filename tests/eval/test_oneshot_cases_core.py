"""Tests for the one-shot case rules and report (issue #8331)."""

from __future__ import annotations

import sys
from pathlib import Path
from typing import Any

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts" / "eval"))

import _oneshot_cases_core as core
import _oneshot_cases_report as report

PATH = "tests/test_tool.py"
FIXED = "def load(path, strict=False):\n    raise ValueError('bad header in file')\n"


def shown(text: str = "load path", visible: str = "") -> core.Shown:
    tests = {PATH: visible} if visible else {}
    return core.Shown(text, tests, frozenset(core.defined_names(FIXED)), FIXED)


def reason(body: str, reviewed: str = "assert 1 == 0", **kwargs: str) -> str | None:
    test = core.TestId(PATH, "", "test_new")
    return core.unfair_reason(test, f"def test_new():\n    {body}\n", reviewed, shown(**kwargs))


class TestFairness:
    def test_a_behavior_failure_on_known_names_is_fair(self) -> None:
        assert reason("assert load(path) == 0") is None

    @pytest.mark.parametrize(
        "message",
        [
            "ImportError: cannot import name 'x'",
            "AttributeError: module has no attribute 'x'",
            "TypeError: load() got an unexpected keyword argument 'strict'",
            "error: failed on setup",
            "fixture 'x' not found",
        ],
    )
    def test_an_interface_failure_is_unfair(self, message: str) -> None:
        assert reason("assert load(path) == 0", message) == "interface"

    @pytest.mark.parametrize(
        "message",
        [
            "TypeError: '<' not supported between instances of 'str' and 'int'",
            "AttributeError: 'NoneType' object has no attribute 'get'",
        ],
    )
    def test_a_crash_on_a_value_is_fair(self, message: str) -> None:
        assert reason("assert load(path) == 0", message) is None

    @pytest.mark.parametrize(
        "head",
        [
            "@pytest.mark.parametrize('x', [tool.strict])\ndef test_other(x):\n    pass\n",
            "from tool import strict\n",
            "class TestB:\n    value = tool.strict\n",
            "def helper(x=tool.strict):\n    pass\n",
        ],
    )
    def test_an_unseen_name_at_import_time_spoils_the_file(self, head: str) -> None:
        source = head + "def test_new():\n    assert load(path)\n"
        test = core.TestId(PATH, "", "test_new")
        assert core.unfair_reason(test, source, "assert 0", shown()) == "hidden-import"

    def test_a_test_the_solver_already_sees_is_a_changed_expectation(self) -> None:
        visible = "def test_new():\n    assert load(path) == 1\n"
        assert reason("assert load(path) == 0", visible=visible) == "changed-expectation"

    def test_a_name_only_the_fix_defines_is_unfair(self) -> None:
        assert reason("assert load(path, strict=True) == 0") == "hidden-name"

    def test_a_patched_name_inside_a_string_counts(self) -> None:
        assert reason("monkeypatch.setattr('tool.strict', 1)") == "hidden-name"

    def test_message_text_only_the_fix_holds_is_unfair(self) -> None:
        assert reason("assert 'bad header' in str(load(path))") == "hidden-text"

    def test_message_text_in_a_raises_match_counts(self) -> None:
        body = "pytest.raises(ValueError, load, path, match='bad header')"
        assert reason(body) == "hidden-text"

    def test_shown_message_text_is_fair(self) -> None:
        body = "assert 'bad header' in str(load(path))"
        assert reason(body, text="load path bad header") is None

    def test_needs_reach_through_a_helper(self) -> None:
        source = "def go():\n    return load(strict=1)\ndef test_new():\n    assert go()\n"
        names, _ = core.names_and_texts(source, core.TestId(PATH, "", "test_new"))
        assert "strict" in names

    def test_a_recursive_helper_ends(self) -> None:
        source = "def go():\n    return go()\ndef test_new():\n    assert go()\n"
        names, _ = core.names_and_texts(source, core.TestId(PATH, "", "test_new"))
        assert names == {"go"}

    def test_a_test_may_name_its_own_variables(self) -> None:
        assert reason("strict = load(path); assert strict == 0") is None

    def test_local_variables_of_the_fix_are_not_names_a_test_needs(self) -> None:
        names = core.defined_names(
            "LIMIT = 1\ndef load(path):\n    count = LIMIT\n    return count\n"
        )
        assert names == {"LIMIT", "load", "path"}

    def test_a_fixture_reaches_the_test_through_its_parameter(self) -> None:
        source = "def ready():\n    return load(strict=1)\ndef test_new(ready):\n    assert ready\n"
        names, _ = core.names_and_texts(source, core.TestId(PATH, "", "test_new"))
        assert "strict" in names


class TestSelection:
    SOURCE = "class TestA:\n" + "".join(
        f"    def test_{n}(self):\n        assert load(path)\n" for n in "abcd"
    )

    def key(self, name: str) -> str:
        return f"tests.test_tool.TestA::test_{name}"

    def test_each_outcome_lands_in_one_bucket(self) -> None:
        gold = {self.key(n): core.PASS for n in "abc"} | {self.key("d"): "assert 0"}
        reviewed = {self.key("a"): "assert 0", self.key("b"): core.PASS}
        visible = "class TestA:\n    def test_b(self):\n        pass\n"
        chosen = core.select_hidden(gold, reviewed, {PATH: self.SOURCE}, shown(visible=visible))
        assert chosen.hidden == [self.key("a")]
        assert chosen.regression == [self.key("b")]
        assert dict(chosen.dropped) == {"not-run-on-reviewed": 1}

    def test_a_passing_test_the_solver_never_sees_is_not_a_regression_test(self) -> None:
        outcomes = {self.key("b"): core.PASS}
        chosen = core.select_hidden(outcomes, outcomes, {PATH: self.SOURCE}, shown())
        assert (chosen.hidden, chosen.regression) == ([], [])

    def test_parameters_are_dropped_from_the_function_name(self) -> None:
        test = core.parse_test_id("tests.test_tool.TestA", "test_a[x::y]", [PATH])
        assert test == core.TestId(PATH, "TestA", "test_a")

    def test_a_module_with_a_longer_name_does_not_match(self) -> None:
        assert core.parse_test_id("tests.test_tool_extra", "test_a", [PATH]) is None


class TestRules:
    @pytest.mark.parametrize(
        ("hidden", "same", "regressed", "expected"),
        [
            (3, 0, 0, core.ONE_SHOT),
            (2, 1, 0, core.SAME_DEFECT),
            (2, 1, 1, core.SAME_DEFECT),
            (2, 0, 1, core.OTHER_FAILURE),
            (3, 0, 1, core.UNRELATED),
        ],
    )
    def test_verdicts(self, hidden: int, same: int, regressed: int, expected: str) -> None:
        run = {"hidden_pass": hidden, "hidden_total": 3, "regression_fail": regressed}
        assert (
            core.verdict({**run, "behavior_fail": 3 - hidden, "same_as_reviewed": same}) == expected
        )

    def test_a_miss_on_names_alone_is_not_graded(self) -> None:
        run = {"hidden_pass": 1, "hidden_total": 3, "regression_fail": 0, "behavior_fail": 0}
        assert core.verdict(run) == core.INTERFACE_ONLY
        assert core.rate_row([core.INTERFACE_ONLY])["graded"] == 0

    @pytest.mark.parametrize(
        ("left", "right"),
        [
            ("assert 1 == 0\n + where 1", "assert 1 == 0"),
            ("no /tmp/pytest-of-a/pytest-1/x", "no /tmp/pytest-of-b/pytest-22/x"),
            ("<f at 0x7f01>", "<f at 0x9a02>"),
            ("commit 262689f336 is gone", "commit 93df59029e is gone"),
        ],
    )
    def test_the_same_failure_has_one_digest(self, left: str, right: str) -> None:
        assert core.failure_digest(left) == core.failure_digest(right)

    def test_another_value_is_another_failure(self) -> None:
        assert core.failure_digest("assert 1 == 0") != core.failure_digest("assert 2 == 0")

    @pytest.mark.parametrize("run", [{"error": "x"}, {"timed_out": True}, {}])
    def test_a_broken_run_is_never_a_failure_of_the_model(self, run: dict[str, Any]) -> None:
        assert core.verdict(run) == core.NO_RESULT

    def test_primary_class_prefers_behavior_then_count_then_name(self) -> None:
        assert core.primary_class(["doc-accuracy", "doc-accuracy", "security"]) == "security"
        assert core.primary_class(["logic-error", "edge-case"]) == "edge-case"
        assert core.primary_class(["doc-accuracy"]) == "doc-accuracy"

    def test_split_cut(self) -> None:
        assert [core.split_of(n) for n in (7380, 7381)] == ["derive", "heldout"]

    def test_solution_share_ignores_short_lines(self) -> None:
        long_line = "return compute_the_expected_value(argument)"
        assert core.solution_share(["x = 1", long_line], f"a\n{long_line}\n") == 1.0
        assert core.solution_share(["x = 1"], "x = 1") == 0.0

    def test_digest_moves_with_every_part_of_the_grader(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        def digests() -> list[str]:
            parts = [({"a": "1"}, {"t": "f"}, ["k"]), ({"a": "2"}, {"t": "f"}, ["k"])]
            parts += [({"a": "1"}, {"t": "g"}, ["k"]), ({"a": "1"}, {"t": "f"}, [])]
            return [core.grader_digest(*part) for part in parts]

        first = digests()
        assert first == digests()
        assert len(set(first)) == 4
        monkeypatch.setattr(core, "RULES_VERSION", core.RULES_VERSION + 1)
        assert not set(first) & set(digests())

    def test_wilson_bounds(self) -> None:
        assert core.wilson(0, 0) == (0.0, 1.0)
        low, high = core.wilson(3, 32)
        assert (round(low, 2), round(high, 2)) == (0.03, 0.24)

    def test_rate_leaves_out_runs_that_say_nothing(self) -> None:
        row = core.rate_row([core.ONE_SHOT, core.SAME_DEFECT, core.NO_RESULT, core.OTHER_FAILURE])
        assert row["graded"] == 3
        assert (row["one_shot"]["hits"], row["same_defect"]["hits"]) == (1, 1)


def corpus_row(case_id: str, pr: int, **extra: Any) -> dict[str, Any]:
    row = {"id": case_id, "pr": pr, "status": "ready", "split": core.split_of(pr)}
    return {**row, "grader": "g", "defect_class": "logic-error", **extra}


def run_row(case_id: str, verdict: str, **extra: Any) -> dict[str, Any]:
    row = {"id": case_id, "model": report.ADMITTING_MODEL, "attempt": 1, "grader": "g"}
    return {**row, "verdict": verdict, "cost_usd": 2.0, "wall_seconds": 10, **extra}


class TestReport:
    CORPUS = [
        corpus_row("a", 1),
        corpus_row("b", 1),
        corpus_row("c", 8000, defect_class="security"),
        corpus_row("d", 8001, status="too-few-fair-tests"),
    ]

    def test_selection_caps_cases_per_pull_request(self) -> None:
        picked = report.select_cases(self.CORPUS, None, 1)
        assert {row["pr"] for row in picked} == {1, 8000}
        assert len(picked) == 2
        assert len(report.select_cases(self.CORPUS, None, 2)) == 3

    def test_selection_by_split_and_by_id(self) -> None:
        assert [r["id"] for r in report.select_cases(self.CORPUS, "heldout", 1)] == ["c"]
        assert [r["id"] for r in report.select_cases(self.CORPUS, None, 1, ["a", "d"])] == ["a"]

    def test_only_a_miss_by_the_admitting_model_counts(self) -> None:
        runs = {
            "x": [run_row("a", core.SAME_DEFECT), run_row("c", core.ONE_SHOT)],
            "y": [run_row("c", core.SAME_DEFECT, model="other")],
        }
        got = report.summarize(self.CORPUS, runs, {})
        assert got["admitted"] == ["a"]
        assert got["discarded"] == {core.ONE_SHOT: ["c"]}
        assert got["ready_not_run"] == 1
        assert got["screens"] == {"ready": 3, "too-few-fair-tests": 1}

    def test_a_run_on_another_grader_is_ignored(self) -> None:
        runs = {"x": [run_row("a", core.SAME_DEFECT, grader="old")]}
        assert report.summarize(self.CORPUS, runs, {})["admitted"] == []

    def test_a_rerun_replaces_only_a_run_with_no_result(self) -> None:
        graders = {"a": "g"}
        broken, good = run_row("a", core.NO_RESULT), run_row("a", core.ONE_SHOT)
        worse = run_row("a", core.SAME_DEFECT)
        assert report.first_attempts([broken, good, worse], graders)["a"] is good

    def test_tables_say_no_data_for_a_class_with_no_reviewer_rate(self) -> None:
        runs = {"x": [run_row("a", core.SAME_DEFECT), run_row("c", core.ONE_SHOT)]}
        rates = {"logic-error": {"hits": 1, "n": 9, "ci95": [0.02, 0.44]}}
        text = report.render_tables(report.summarize(self.CORPUS, runs, rates))
        assert "| logic-error | 0/1 (0%, CI 0% to 79%) | 1/1 (100%, CI 21% to 100%) | 1/9" in text
        assert (
            "| security | 1/1 (100%, CI 21% to 100%) | 0/1 (0%, CI 0% to 79%) | no data |" in text
        )

    def test_cost_names_runs_that_reported_none(self) -> None:
        cost = report.run_cost([run_row("a", core.ONE_SHOT), run_row("b", "x", cost_usd=None)])
        assert (cost["unmeasured"], cost["cost_usd"], cost["wall_seconds_per_run"]) == (
            1,
            2.0,
            10.0,
        )
