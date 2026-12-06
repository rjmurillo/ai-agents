"""CodeRabbit pass 5, group A: titles, trailers, fences, comments, quotes and cut reasons."""

from __future__ import annotations

import time
from pathlib import Path
from typing import TYPE_CHECKING

import adr_reason
import adr_shape
import pytest

from tests.step_meter import steps_in
from tests.step_mutants import mutant_of

if TYPE_CHECKING:
    from collections.abc import Callable

F3 = "`" * 3
LIMIT_S = 1.0


def _reason(body: str, title: str = "Adopt X for parsing") -> str | None:
    reason: str | None = adr_reason.extract_reason(title, body)
    return reason


def _rationale(body: str, subject: str = "Use a queue for background jobs") -> bool:
    stated: bool = adr_shape.has_stated_rationale(subject, body)
    return stated


# A1: a release title with a decision after its version reaches the rationale gate


def test_a_release_title_that_states_a_policy_is_a_decision() -> None:
    subject = "Release 2.4 under the canary policy"

    assert not adr_shape.is_release_or_bump_subject(subject)
    assert adr_shape.is_decision_commit(subject)


@pytest.mark.parametrize(
    "subject", ["Release 2.4", "Release v2.4.0-rc.1", "Released 5.11.2 with the fixes below"]
)
def test_a_version_only_or_plain_release_title_stays_housekeeping(subject: str) -> None:
    assert adr_shape.is_release_or_bump_subject(subject)


# A2: a reason hard-wrapped after its causal marker stays one unit


def test_a_reason_wrapped_after_because_is_joined() -> None:
    body = "We chose this design because\nPostgreSQL handles the load without replicas."

    assert _reason(body) == (
        "We chose this design because PostgreSQL handles the load without replicas."
    )


def test_short_list_items_still_split() -> None:
    body = "Fast startup\nLow memory use on small hosts\nWe keep it because the old one leaked."

    assert _reason(body) == "We keep it because the old one leaked."


# A3: an unindented footer continuation line before BREAKING CHANGE


def test_an_unindented_footer_value_line_does_not_hide_a_breaking_footer() -> None:
    body = (
        "Body.\n\nNotes: The rollout has two phases.\nThe second phase starts in June.\n"
        "BREAKING CHANGE: Remove the legacy wire format."
    )

    assert adr_reason.breaking_change("feat: new wire format", body)


@pytest.mark.parametrize(
    "paragraph",
    [
        "Some prose first.\nBREAKING CHANGE: Remove the legacy wire format.",
        "The rollout has two phases.\nNotes: x\nBREAKING CHANGE: Remove the legacy wire format.",
    ],
)
def test_a_breaking_paragraph_must_open_with_a_footer(paragraph: str) -> None:
    assert not adr_reason.breaking_change("feat: new wire format", f"Body.\n\n{paragraph}")


# A4: a Change-Id trailer is not a rationale, an Issue sentence still is


@pytest.mark.parametrize(
    "body", ["Change-Id: I1234", "Reviewed-on: https://r.example/c/1", "Issue: #123"]
)
def test_a_known_trailer_is_not_a_rationale(body: str) -> None:
    assert not _rationale(body, "feat: Switch to a shared worker queue")


def test_an_issue_line_that_explains_the_problem_is_a_rationale() -> None:
    assert _rationale("Issue: users get a 500 when the token expires", "feat: Switch queues")


# A5: mechanical prefixes match whole words only


@pytest.mark.parametrize(
    "subject",
    ["Mergeable queues must preserve arrival order", "Choreography must preserve event order"],
)
def test_a_word_that_starts_with_a_mechanical_prefix_is_a_decision(subject: str) -> None:
    assert adr_shape.is_decision_commit(subject)


@pytest.mark.parametrize(
    "subject",
    ["Merge pull request #12 from o/branch", "chore: tidy the whole thing up now", "wip"],
)
def test_a_mechanical_prefix_word_is_still_mechanical(subject: str) -> None:
    pattern = adr_shape.mechanical_subject_regex(adr_shape.MECHANICAL_SUBJECT_PREFIXES)

    assert pattern.search(subject)


def test_a_punctuation_prefix_still_matches_before_a_colon() -> None:
    assert adr_shape.mechanical_subject_regex(["c++"]).search("c++: rebuild the parser")


# A6: inline code is not the author's rationale


def test_a_because_inside_inline_code_does_not_score() -> None:
    assert _reason("The sample prints `because old clients ignore the header`.") is None


def test_a_because_in_prose_around_inline_code_still_scores() -> None:
    body = "We set `X-Mode` on every call because old clients ignore the header."

    assert _reason(body) == "We set X-Mode on every call because old clients ignore the header."


def test_a_sentence_break_inside_inline_code_does_not_leak_a_reason() -> None:
    assert _reason("The sample prints `Done. Because old clients ignore it, we retry.`") is None


def test_a_because_inside_double_backtick_code_does_not_score() -> None:
    assert _reason("The sample prints ``because old clients ignore the header``.") is None


def test_a_url_in_inline_code_does_not_swallow_the_closing_backtick() -> None:
    body = "We call `https://x.example/api` because the `v1` path drops writes under load."

    assert _reason(body) == "We call because the v1 path drops writes under load."


# A7: an empty heading does not swallow the next line as a release heading


def test_an_empty_heading_does_not_turn_the_next_line_into_a_release_heading() -> None:
    reason = "1.2 is the minimum version because older readers cannot decode these headers."

    assert _reason(f"# \n{reason}", "Raise the minimum reader version") == reason


def test_a_same_line_release_heading_still_stops_extraction() -> None:
    body = "## 1.2\n\nWe moved because older readers cannot decode these headers."

    assert _reason(body, "Raise the minimum reader version") is None


# A8: Unicode padding after a fence mark is not a closer


def test_a_nbsp_after_a_fence_mark_does_not_close_the_fence() -> None:
    body = f"Body.\n\n{F3}\n{F3} \nBREAKING CHANGE: sample only\n{F3}"

    assert not adr_reason.breaking_change("feat: x", body)


# A9: fenced examples inside a blockquote


QUOTED = f"> {F3}\n> We retry because the API drops bursts of calls.\n> {F3}"


def test_a_quoted_fence_is_not_a_rationale() -> None:
    assert not _rationale(QUOTED)
    assert _reason(QUOTED) is None


def test_quoted_prose_around_a_quoted_fence_still_counts() -> None:
    body = f"> We use a queue because the API drops bursts.\n{QUOTED}"

    assert _reason(body) == "We use a queue because the API drops bursts."


def test_an_unclosed_quoted_fence_ends_with_its_blockquote() -> None:
    body = f"> {F3}\n> example because code\n\nWe use a queue because the API drops bursts."

    assert _reason(body) == "We use a queue because the API drops bursts."


# A10: a cut reason must keep part of its cause


def test_a_cut_that_leaves_only_the_marker_is_dropped() -> None:
    assert _reason("word " * 34 + "because replicas lose writes.") is None


def test_a_cut_that_keeps_part_of_the_cause_is_shown() -> None:
    body = "word " * 30 + "because replicas lose writes when the primary fails over twice in a row."

    reason = _reason(body)

    assert reason is not None and reason.endswith("because replicas lose writes...")


def test_a_reason_that_fits_is_kept_whole() -> None:
    body = "word " * 20 + "because replicas lose writes."

    assert _reason(body) == body.strip()


# A11: an unclosed fence is code to the end of the body (CommonMark 0.31.2)


def test_an_unclosed_tilde_fence_hides_a_breaking_footer() -> None:
    body = "~~~text\n\nBREAKING CHANGE: The old API is removed."

    assert not adr_reason.breaking_change("feat: x", body)


@pytest.mark.parametrize(
    ("subject", "body"),
    [
        ("feat: x", "Body.\n\nBREAKING CHANGE: The old API is removed."),
        ("feat!: x", f"{F3}\nunclosed"),
    ],
)
def test_an_unfenced_footer_and_a_bang_subject_stay_breaking(subject: str, body: str) -> None:
    assert adr_reason.breaking_change(subject, body)


# A12: text inside a quotation is not the author's rationale


def test_a_quoted_sentence_break_does_not_leak_a_reason() -> None:
    body = 'The guide says "Do not retry. Because retries overload the node during recovery."'

    assert _reason(body) is None


@pytest.mark.parametrize(
    "body",
    [
        'Set the panel to 12" wide. We keep it because the old layout broke on phones.',
        'The "legacy mode is gone. We keep it because the old layout broke on phones.',
    ],
)
def test_a_reason_after_an_unmatched_quote_mark_still_qualifies(body: str) -> None:
    assert _reason(body) == "We keep it because the old layout broke on phones."


def test_a_reason_with_a_quoted_word_after_a_stray_inch_mark_qualifies() -> None:
    body = 'The 12" panel ships today. We chose it because "retina" screens cost more.'

    assert _reason(body) == 'We chose it because "retina" screens cost more.'


# A13: a fence marker indented four columns is not a fence


REASON = "We use a queue because bursts overload the API."


@pytest.mark.parametrize("indent", ["    ", "\t"])
def test_an_indented_marker_does_not_open_a_fence(indent: str) -> None:
    body = f"{indent}{F3}\n\n{REASON}"

    assert _rationale(body)
    assert _reason(body) == REASON


@pytest.mark.parametrize("indent", ["    ", "\t"])
def test_an_indented_marker_line_alone_is_not_a_rationale(indent: str) -> None:
    assert not _rationale(f"{indent}{F3}")


@pytest.mark.parametrize("mark", [F3, "~~~"])
def test_an_indented_marker_line_is_never_part_of_the_extracted_reason(mark: str) -> None:
    body = f"    {mark}\nretry because the API drops bursts of calls\n    {mark}"

    # No indented-code rule exists, so the inner line is prose; the marker lines are not.
    assert _reason(body) == "retry because the API drops bursts of calls"


def test_an_indented_marker_inside_a_fence_does_not_close_it() -> None:
    body = f"{F3}\nold = 1\n    {F3}\nnew = 2 because it is faster\n{F3}"

    assert not _rationale(body)
    assert _reason(body) is None


@pytest.mark.parametrize("indent", ["    ", "\t"])
def test_an_indented_marker_inside_a_fence_does_not_close_it_for_breaking(indent: str) -> None:
    body = f"Body.\n\n{F3}\n{indent}{F3}\nBREAKING CHANGE: sample only\n{F3}"

    assert not adr_reason.breaking_change("feat: x", body)


# A14: HTML comments are template text, not a rationale


def test_a_template_comment_is_not_a_rationale() -> None:
    assert not _rationale("<!-- Describe why this change is needed. -->", "Use SQLite for storage")


def test_prose_after_a_closed_comment_still_counts() -> None:
    assert _rationale("<!-- template -->\nWe use SQLite because the client runs offline.")


@pytest.mark.parametrize(
    "body",
    [
        f"<!-- {F3} -->\nWe use SQLite because the client runs offline.",
        f"{F3}\n<!--\n{F3}\nWe use SQLite because the client runs offline.",
    ],
)
def test_a_fence_and_a_comment_do_not_hide_prose_outside_them(body: str) -> None:
    assert _rationale(body)


# Every new or changed pattern stays linear on 64 KiB of hostile input


_K = 64 * 1024
# Clock kept: the line-start patterns on a run of quote marks, a quote then spaces, and a long
# word. No count sees it: 784 to 1,146 steps on 64 KiB inputs, the cost is inside one regex
# call. Without its first ^, CONVENTIONAL_PREFIX ("prefix word") and TRAILER ("spaces after a
# quote") each do not finish in 4 s. A check for a nested unbounded repeat flags the shipped
# _BLANK_LINES and FIXES_ONLY, which are linear, so it cannot replace this clock. The ten
# inputs that run Python loops are in _STEP_CASES, counted in steps.
_HOSTILE = {
    "quote marks": ">" * _K,
    "spaces after a quote": ">" + " " * _K + "x",
    "prefix word": "merge" + "a" * _K,
}


def _hostile_calls(text: str) -> str:
    return repr(
        (
            adr_shape.CODE_BLOCK.sub("\n", text),
            adr_shape.has_stated_rationale("feat: Switch to bounded queues", text),
            adr_shape.is_decision_commit(text),
            adr_reason.breaking_change("feat: x", text),
            adr_reason.extract_reason("Adopt X", text),
        )
    )


@pytest.mark.parametrize("text", _HOSTILE.values(), ids=_HOSTILE.keys())
def test_the_pass5_patterns_are_linear_on_hostile_input(text: str) -> None:
    start = time.perf_counter()

    _hostile_calls(text)

    assert time.perf_counter() - start < LIMIT_S


# The same calls on the ten inputs whose cost is Python loops (132,146 to 1,469,011 steps at
# 64 KiB), counted in steps so a loaded runner cannot fail them. extract_reason reads only the
# first 6,000 characters, so every size stays under that. Twice the size costs 1.59 to 1.99
# times the steps as shipped, and 3.1 to 4.0 times with a loop that rescans. Regex cost on these
# ten inputs is no longer clocked. A review sweep on 2026-12-05 of every `^` drop and `[ \t]`
# to `\s` variant of the 55 pattern constants in adr_reason and adr_shape found none slow only
# on these inputs. Dropping the `^` of CONVENTIONAL_PREFIX, TRAILER or FIXES_ONLY is slow only
# on the three inputs above, which keep their clock.
_STEP_CASES: dict[str, Callable[[int], str]] = {
    "quoted openers": lambda count: f"> {F3}\n" * count,
    "quoted near closers": lambda count: f"> {F3}\n" + f"> {F3} x\n" * count,
    "indented markers": lambda count: f"    {F3}\n" * count,
    "release tail": lambda count: "Release 1.2 " + "word " * count,
    "release version": lambda count: "Release 1." + "1." * count + "x y",
    "breaking footers": lambda count: "Notes: x\n" + "plain line\n" * count + "BREAKING CHANGE: y",
    "quotes": lambda count: '"a. B ' * count,
    "inline code": lambda count: "`a` " * count,
    "becauses": lambda count: "because " * count,
    "empty headings": lambda count: "# \n" * count,
}
_SCRIPTS = Path(adr_reason.__file__).parent
_LINEAR_GROWTH = 2.2
# 250 and 500 units. The four cases that read a sentence character by character cost a quadratic
# mutant a million steps at 250, so they run 50 and 100.
_LETTER_CASES = ("release tail", "release version", "becauses", "inline code")


def _steps(case: str, count: int) -> int:
    text = _STEP_CASES[case](count)
    return steps_in(lambda: _hostile_calls(text), _SCRIPTS)


def _assert_steps_double(case: str) -> None:
    low, high = (50, 100) if case in _LETTER_CASES else (250, 500)
    small, large = _steps(case, low), _steps(case, high)
    if small < low:
        pytest.fail(f"{case}: the meter counted {small} steps for {low}, nothing ran")
    if large > _LINEAR_GROWTH * small:
        pytest.fail(
            f"{case} is not linear: {small} steps for {low}, {large} for {high}, "
            f"over the {_LINEAR_GROWTH} times bound"
        )


@pytest.mark.parametrize("case", _STEP_CASES)
def test_the_python_loops_over_hostile_input_grow_in_linear_steps(case: str) -> None:
    _assert_steps_double(case)


# One expression of the shipped code, and what replaces it: a rescan of everything seen so far,
# per line, per sentence break or per character. The answers stay the same, the steps turn
# quadratic.
_LINE = '    for line in text.split("\\n"):\n'
_BREAK = "    for match in _SENTENCE_BREAK.finditer(text):\n"


def _rescanning(loop: str, item: str) -> tuple[str, str]:
    seen = f"        seen.append({item})\n        sum(1 for _ in seen)\n"
    return loop, f"    seen: list[object] = []\n{loop}{seen}"


_FENCES = ("_outside_fences", *_rescanning(_LINE, "line"))
_SENTENCES = ("_split_sentences", *_rescanning(_BREAK, "match"))
_LETTERS = (
    "_is_mostly_english",
    "    letters = sum(1 for ch in text if ch.isalpha())\n",
    "    letters = sum(1 for ch in text if all(True for _ in text) and ch.isalpha())\n",
)
# One mutant serves every case whose cost sits in its function: _outside_fences is the loop of
# breaking_change, _is_mostly_english reads each sentence character by character.
_FENCE_CASES = (
    "quoted openers",
    "quoted near closers",
    "indented markers",
    "breaking footers",
    "empty headings",
)
_CONTROLS = (
    [(case, _FENCES) for case in _FENCE_CASES]
    + [(case, _LETTERS) for case in _LETTER_CASES]
    + [("quotes", _SENTENCES)]
)


@pytest.mark.parametrize(
    "control", _CONTROLS, ids=[f"{row[0]} in {row[1][0]}" for row in _CONTROLS]
)
def test_the_step_bound_fails_on_a_mutant_that_rescans(
    control: tuple[str, tuple[str, str, str]], monkeypatch: pytest.MonkeyPatch
) -> None:
    case, (name, old, new) = control
    text = _STEP_CASES[case](20)
    expected = _hostile_calls(text)
    monkeypatch.setattr(adr_reason, name, mutant_of(adr_reason, name, old, new))
    if _hostile_calls(text) != expected:
        pytest.fail("the mutant changes the answers, not only the cost")
    # "DID NOT RAISE" below means the meter no longer sees this loop: the check is blind.
    with pytest.raises(pytest.fail.Exception, match="is not linear"):
        _assert_steps_double(case)


# A-echo: a long title restated with a short reason after it keeps the reason

LONG_TITLE = (
    "Use SQLite as the primary local database for mobile clients operating in environments"
    " where network connections are unreliable or unavailable"
)


def test_a_long_title_restated_with_a_short_reason_keeps_the_reason() -> None:
    body = f"{LONG_TITLE} because access fails often."

    assert _reason(body, LONG_TITLE) == body


def test_a_long_title_restated_alone_is_still_an_echo() -> None:
    assert _reason(f"{LONG_TITLE}.", LONG_TITLE) is None


def test_a_title_that_already_says_because_is_an_echo_when_restated() -> None:
    title = "Use SQLite for local storage because devices often lose network access"

    assert _reason(f"{title}.", title) is None
