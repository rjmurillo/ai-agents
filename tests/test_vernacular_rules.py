"""Tests for the vernacular gate's finding rules and suggestions (issue #8342)."""

from __future__ import annotations

from typing import TYPE_CHECKING

import pytest

from scripts.ci import vernacular_rules as rules
from scripts.ci.vernacular_suggest import EM_DASH, EN_DASH, PLAIN_WORDS, suggest_line
from tests.lib.expectations import expect, expect_equal

if TYPE_CHECKING:
    from pathlib import Path

BANNED = rules.load_banned_words()


def _kinds(text: str, changed: set[int] | None = None) -> list[str]:
    lines = changed if changed is not None else set(range(1, len(text.split("\n")) + 1))
    return [tell.kind for tell in rules.find_tells(text, lines, BANNED)]


@pytest.mark.parametrize(
    ("text", "kind"),
    [
        ("This is a crucial step.", "banned_word"),
        ("These results underscore the need for care.", "banned_word"),
        ("A fast, robust design wins.", "banned_word"),
        ("It is a fast, robust, simple, clean design.", "banned_word"),
        ("It works, robust, simple, clean, fast.", "banned_word"),
        ("The results underscore a need.", "banned_word"),
        ('A 5" disk is a crucial part, see "x".', "banned_word"),
        ("They wrote \u201ca crucial step.", "banned_word"),
        ("The gap is not semantic understanding, it is time.", "contrast_framing"),
        ("Want me to fix this?", "trailing_offer"),
        (f"One thing {EM_DASH} then another.", "em_dash"),
        (f"Pages 3{EN_DASH}4.", "en_dash"),
        # A dash fails also inside quotes, because the character itself is banned.
        (f'They wrote "one {EM_DASH} two" there.', "em_dash"),
    ],
)
def test_a_tell_on_a_changed_line_is_reported(text: str, kind: str) -> None:
    expect_equal(_kinds(text), [kind])


@pytest.mark.parametrize(
    "text",
    [
        "The leading underscore marks it private.",
        "An underscore-prefixed name is private.",
        'The paper reports "significant compatibility" here.',
        "The paper reports \u201csignificant compatibility\u201d here.",
        "Cut stock words: delve, harness, utilize, leverage as a verb.",
        "| Era | foster, multifaceted, pivotal, quietly |",
        "See decision-a-parsed-judge-passed-a-significant-mcnemar for it.",
        "An architecturally significant requirement needs an ADR.",
        "The effect is not statistically significant.",
        "Report three significant figures.",
        "Use Distractor-Robust Prompting here.",
        "Run `robust` first.",
        "However, the comprehensive list stays.",
        "```text\nA crucial line of sample output.\n```",
        "A plain line with nothing in it.",
        "",
    ],
)
def test_a_literal_use_is_not_reported(text: str) -> None:
    expect_equal(_kinds(text), [])


def test_prose_dense_with_banned_words_is_reported() -> None:
    expect_equal(_kinds("This robust and pivotal change is crucial."), ["banned_word"] * 3)


def test_only_changed_lines_are_reported() -> None:
    text = "A crucial line.\nA pivotal line.\n"
    expect_equal([t.line for t in rules.find_tells(text, {2}, BANNED)], [2])
    expect_equal(_kinds(text, set()), [])


def test_a_wrapped_tell_is_anchored_on_its_changed_line() -> None:
    text = "The gap is not semantic understanding,\nit is time.\n"
    (tell,) = rules.find_tells(text, {2}, BANNED)
    expect_equal((tell.line, tell.anchor), (1, 2))


def test_a_wrapped_tell_with_inline_code_reaches_its_last_line() -> None:
    text = "The gap is not `a_long_name` semantic understanding,\nit is time.\n"
    (tell,) = rules.find_tells(text, {2}, BANNED)
    expect_equal((tell.line, tell.anchor), (1, 2))


def test_a_signpost_is_placed_on_its_own_line() -> None:
    text = "Intro.\n\nHonestly, it works.\n"
    (tell,) = rules.find_tells(text, {2, 3}, BANNED)
    expect_equal((tell.line, tell.anchor), (3, 3))
    expect_equal(_kinds(text, {2}), [])


def test_an_open_fence_is_found_by_its_first_line() -> None:
    expect_equal(rules.open_fence_line("plain\n```\nA crucial line.\n"), 2)
    expect_equal(rules.open_fence_line("```\ncode\n```\n"), None)


@pytest.mark.parametrize(
    ("content", "cause"), [(b"# Voice\n", "Banned Vocabulary"), (b"\xff\xfe\xff", "cannot read")]
)
def test_an_unusable_rule_file_is_an_error(tmp_path: Path, content: bytes, cause: str) -> None:
    rule = tmp_path / "src/claude/rules/voice.md"
    rule.parent.mkdir(parents=True)
    rule.write_bytes(content)
    with pytest.raises(rules.VernacularError, match=cause) as caught:
        rules.load_banned_words(tmp_path)
    expect(caught.value.code == rules.EXIT_CONFIG, "wrong exit code")


def test_a_missing_rule_file_is_an_error(tmp_path: Path) -> None:
    with pytest.raises(rules.VernacularError, match="cannot read"):
        rules.load_banned_words(tmp_path)


@pytest.mark.parametrize("end", ["\n", "\r\n", "\r"])
@pytest.mark.parametrize("inner", ["", "\x0b", "\x0c", "\x85", "\u2028"])
def test_lines_are_numbered_as_the_scanner_numbers_them(end: str, inner: str) -> None:
    text = f"one{inner}two{end}{end}A crucial line.{end}"
    lines = rules.source_lines(text)
    (tell,) = rules.find_tells(text, set(range(1, len(lines) + 1)), BANNED)
    expect_equal(lines[tell.line - 1], "A crucial line.")
    expect_equal(len(lines), 3)


def test_every_plain_word_replaces_a_word_the_rule_bans() -> None:
    expect_equal(set(PLAIN_WORDS) - BANNED, set())
    expect_equal(set(PLAIN_WORDS.values()) & BANNED, set())


def _suggest(line: str) -> str | None:
    tells = rules.find_tells(line, {1}, BANNED)
    expect(tells, f"no tell in {line!r}")
    return suggest_line(line, [(tell.column, tell.match) for tell in tells])


@pytest.mark.parametrize(
    ("line", "want"),
    [
        ("This is a crucial step.", "This is an important step."),
        ("An intricate plan.", "A complex plan."),
        ("- Significant and PIVOTAL work", "- Major and IMPORTANT work"),
        (f"One thing {EM_DASH} then another.", "One thing, then another."),
        (f"One thing{EM_DASH}then another.", "One thing, then another."),
        (f"- **Name** {EM_DASH} what it does", "- **Name**: what it does"),
        (f"- `name` {EM_DASH} what it does", "- `name`: what it does"),
        (f"# Title {EM_DASH} part", "# Title: part"),
        (f"Pages 3{EN_DASH}4.", "Pages 3-4."),
        (f"| a | {EM_DASH} | b |", "| a | - | b |"),
        (f"In 2019{EN_DASH}2021 and 2022 {EN_DASH} 2024.", "In 2019-2021 and 2022-2024."),
        (f"From $5 {EN_DASH} $10.", "From $5-$10."),
        (f"One thing {EM_DASH}", "One thing,"),
        (f"One thing {EM_DASH} a hard break  ", "One thing, a hard break  "),
        ("Take a **crucial** step.", "Take an **important** step."),
        ("See [a robust design](#robust).", "See [a reliable design](#robust)."),
        (f"A crucial thing {EM_DASH} and a robust one.", "An important thing, and a reliable one."),
    ],
)
def test_a_suggestion_rewrites_the_whole_line(line: str, want: str) -> None:
    expect_equal(_suggest(line), want)


def test_a_suggestion_clears_the_line_it_rewrites() -> None:
    fixed = _suggest(f"A crucial thing {EM_DASH} and a robust one.") or ""
    expect_equal(_kinds(fixed), [])


@pytest.mark.parametrize(
    "line",
    [
        "The security landscape moves.",
        "Want me to fix this?",
        "Set robust: true here.",
        "Pass --robust to it.",
        "Caf\ufffd is a robust choice.",
    ],
)
def test_a_tell_with_no_plain_word_has_no_suggestion(line: str) -> None:
    expect_equal(_suggest(line), None)


@pytest.mark.parametrize(
    "line",
    [
        f"{EM_DASH} an item",
        f"> {EM_DASH} a name",
        f"\t{EN_DASH} an item",
        f"\u00a0{EN_DASH} an item",
        f"1. {EM_DASH} an item",
        f"- [ ] {EM_DASH} a task",
        f"> [!NOTE] {EM_DASH} a title",
        f"Done. {EM_DASH} Next step",
        f"Note: {EM_DASH} the rest",
        f'The "{EM_DASH}" mark',
        f"**Bold {EM_DASH}** text",
        f"See https://example.com/a{EM_DASH}b here.",
        f"Use {EM_DASH} {EM_DASH} now",
    ],
)
def test_a_dash_that_holds_the_markdown_together_has_no_suggestion(line: str) -> None:
    expect_equal(_suggest(line), None)


def test_a_long_run_of_spaces_does_not_stall_a_suggestion() -> None:
    line = f"{' ' * 20_000}x {EM_DASH} y"
    expect_equal(suggest_line(line, [(20_003, EM_DASH)]), f"{' ' * 20_000}x, y")


def test_a_mark_that_does_not_match_the_line_is_ignored() -> None:
    expect_equal(suggest_line("plain text", [(1, "crucial")]), None)
