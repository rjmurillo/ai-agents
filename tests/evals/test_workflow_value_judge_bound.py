"""Tests for the bounded, linear sanitizer input of wv_judge."""

from __future__ import annotations

import time
from typing import TYPE_CHECKING

from evals.workflow_value import wv_judge
from tests.require_support import require as verify
from tests.require_support import require_equal as verify_equal

if TYPE_CHECKING:
    import pytest

BUDGET_SECONDS = 2.0
BOUND = wv_judge.MAX_DELIVERABLE_CHARS


def test_input_under_the_bound_is_unchanged() -> None:
    text = "see /home/u/.claude/x and plugins/cache y " * 10
    verify_equal(wv_judge.bound_input(text), text)
    exact = "a " * (BOUND // 2)
    verify_equal(wv_judge.bound_input(exact), exact)


def test_redaction_under_the_bound_matches_the_unbounded_result() -> None:
    text = "Read /home/u/.claude/skills/x/SKILL.md and project-toolkit:foo for Claude Code."
    want = wv_judge.sanitize(text)
    verify_equal(wv_judge.sanitize(wv_judge.bound_input(text)), want)
    verify("claude" not in want.lower() and "toolkit" not in want.lower())


def test_over_bound_input_is_cut_and_loses_the_partial_word() -> None:
    text = "word " * (BOUND // 5) + "project-toolkit-tail-" * 50
    bounded = wv_judge.bound_input(text)
    verify(len(bounded) <= BOUND)
    verify(not bounded.endswith(("project", "proj", "project-toolk")))
    cut_at_space = "a" * (BOUND - 1) + " " + "b" * 50
    verify_equal(wv_judge.bound_input(cut_at_space), "a" * (BOUND - 1))
    verify_equal(wv_judge.bound_input("z" * (BOUND + 10)), "z" * BOUND)
    short = "a " * 10 + "b" * 400
    verify_equal(len(wv_judge.bound_input("q" * (BOUND - 400) + short + "tail")), BOUND)


def test_build_prompt_bounds_the_body_before_the_patterns_run(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    seen: list[int] = []
    original = wv_judge.sanitize

    def spy(text: str) -> str:
        seen.append(len(text))
        return original(text)

    monkeypatch.setattr(wv_judge, "sanitize", spy)
    monkeypatch.setattr(wv_judge, "rubric", lambda *_a: [])
    monkeypatch.setattr(wv_judge, "task_prompt", lambda *_a: "p")
    track = {"deliverable": "d.md", "rubric": [], "prompt": "p"}
    wv_judge.build_prompt(track, {"comments": []}, "x " * (BOUND * 4))
    verify(seen and max(seen) <= BOUND)


def test_adversarial_inputs_stay_inside_a_time_budget() -> None:
    cases = [
        "/" * (BOUND * 8),
        "a/" * (BOUND * 4),
        "x/.claude" * (BOUND * 2),
        "skills/" + "a" * (BOUND * 8),
        "skills/a/references/" + "a." * (BOUND * 4),
        "/plugins/cach" * (BOUND * 2),
    ]
    for case in cases:
        start = time.perf_counter()
        wv_judge.sanitize(wv_judge.bound_input(case))
        took = time.perf_counter() - start
        verify(took < BUDGET_SECONDS, f"{took:.2f}s for {case[:20]!r}")


def test_sanitizer_is_linear_on_the_whole_pattern_set_without_the_bound() -> None:
    """The path pattern alone must not go quadratic on one long run of non-space text."""
    run = "a/" * 50000
    start = time.perf_counter()
    wv_judge.sanitize(run)
    verify(time.perf_counter() - start < BUDGET_SECONDS)


def test_paths_that_name_a_harness_are_still_redacted_mid_token() -> None:
    text = "(see /home/u/.claude/x), also /a/codex-home/b and `~/.agents/z`"
    out = wv_judge.sanitize(text)
    verify("claude" not in out and "codex" not in out and ".agents" not in out)
