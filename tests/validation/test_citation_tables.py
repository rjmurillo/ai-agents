"""Truth table for GFM table-row detection in the citation-freshness gate."""

from __future__ import annotations

import time
from pathlib import Path
from typing import TYPE_CHECKING

import pytest

from scripts.validation import citation_tables
from scripts.validation.citation_tables import table_row
from tests.linear_scaling_helpers import assert_linear_growth
from tests.step_meter import steps_in

if TYPE_CHECKING:
    from collections.abc import Callable


def _rows(text: str) -> list[bool]:
    lines = text.split("\n")
    return [table_row(lines, index) for index in range(len(lines))]


def _scan(text: str) -> list[bool]:
    return citation_tables._scan_rows(text.split("\n"))


# Each case: Markdown text, expected row flags per line, test id.
_TRUTH_TABLE: list[tuple[str, list[bool], str]] = [
    ("| a | b |\n|---|---|\n| x | y |", [True, True, True], "piped"),
    ("a | b\n--- | ---\nx | y", [True, True, True], "pipeless"),
    ("> | a |\n> |---|\n> | x |", [True, True, True], "blockquote"),
    ("| a |\n|---|\n| x |", [True, True, True], "single-column"),
    ("a | b\n-|-\nx | y", [True, True, True], "dash-delimiter"),
    ("a | b\n- | -\nx | y", [False] * 3, "dash-space-is-a-list-item"),
    ("a | b\n-\t| -\nx | y", [False] * 3, "dash-tab-is-a-list-item"),
    ("a | b\n---\t| ---\nx | y", [True] * 3, "tab-in-delimiter"),
    *(
        (f"| A |\n|{space}--- |\n| row |", [True] * 3, f"ascii-space[{space!r}]")
        for space in ("\f", "\v")
    ),
    *(
        (f"| A |\n|{space}--- |\n| row |", [False] * 3, f"delimiter-space[{space!r}]")
        for space in ("\u00a0", "\u3000", "\x1f", "\x85")
    ),
    ("|\n|---|\n| row |", [False] * 3, "lone-pipe-header-has-no-cells"),
    *(
        (f"| a |\n{row}\n| x |", [False] * 3, f"one-cell-delimiter-pad[{row!r}]")
        for row in ("\u00a0:-:", ":-:\u00a0", "\u3000:-:", ":-:\u3000")
    ),
    ("| a |\n :-:\t\n| x |", [True] * 3, "one-cell-delimiter-ascii-pad"),
    ("|\n|\n| row |", [False] * 3, "lone-pipe-is-no-delimiter"),
    ("||\n|---|\n| row |", [True] * 3, "empty-cell-header"),
    ("> para\nA | B\n--- | ---\nx | y", [False] * 4, "lazy-quote-paragraph"),
    ("- item\na | b\n|---|---|\n| x | y |", [False] * 4, "lazy-item-paragraph"),
    ("- a\n  - b\n  c | d\n  --- | ---", [False] * 4, "lazy-nested-item"),
    ("> | a | b |\n> |---|---|\nA | B\n--- | ---\nx | y", [True] * 5, "quote-table-then-new-table"),
    ("- | a | b |\n  |---|---|\nA | B\n--- | ---\nx | y", [True] * 5, "item-table-then-new-table"),
    (
        "> para\nlazy\n> a | b\n> |---|---|\n> x | y",
        [False, False, True, True, True],
        "lazy-then-requote",
    ),
    ("> para\nlazy\n\nA | B\n--- | ---", [False] * 3 + [True] * 2, "lazy-then-blank"),
    (
        "a | b\n|---|---|\n| x | y |\n|\n| z | w |",
        [True] * 3 + [False] * 2,
        "lone-pipe-row-ends-table",
    ),
    (
        "a | b\n|---|---|\n| x | y |\n    | code |\n| z | w |",
        [True] * 3 + [False] * 2,
        "indented-code-ends-table",
    ),
    *(
        (text, [False] * text.count("\n") + [False], f"failed-delimiter-bars[{n}]")
        for n, text in enumerate(
            (
                "a | b\n| a |\n|---|---|\nx | y | z\n:-:|-|-\nr | s | t",
                "|---|---|\n|---|---|---|\na | b\n|---|---|",
                "prose\n--- | ---\na | b\n|---|---|",
                "a | b\n:-:\nc | d\n|---|---|",
                "> a | b | c\n> |---|---|\n> c | d\n> |---|---|",
            )
        )
    ),
    ("> para\n\u00a0\nA | B\n--- | ---", [False] * 4, "nbsp-line-is-text"),
    ("- item\n\x0c\na | b\n|---|---|", [False] * 4, "form-feed-line-is-text"),
    ("- item\n\x0b\na | b\n|---|---|", [False] * 4, "vertical-tab-line-is-text"),
    ("> para\n\u3000\nA | B\n--- | ---", [False] * 4, "ideographic-space-line-is-text"),
    ("- a\n> b | c\n> --- | ---", [False, True, True], "item-then-quote-table"),
    ("- a\n\n      code\nA | B\n--- | ---", [False] * 3 + [True] * 2, "indented-code-after-item"),
    ("> para\n> 1.\nA | B\n--- | ---", [False] * 4, "empty-ordered-marker-is-text"),
    ("> para\n> *\nA | B\n--- | ---", [False] * 4, "empty-bullet-is-text"),
    ("a | b | c\n|---|---|\n2. x | y\n   |---|---|", [False] * 4, "ordered-two-after-failed-table"),
    (
        "    x | y\n--- | ---\na | b\n|---|---|",
        [False, False, True, True],
        "code-header-then-table",
    ),
    ("> para\npara\n> |---|---|\n> |---|---|", [False] * 4, "lazy-requote-delimiters"),
    ("a | b\n|---|---|\n2. x\nc | d", [True, True, False, False], "ordered-two-ends-table"),
    ("a | b\n|---|---|\n<span>\nc | d", [True, True, False, False], "html-after-table-row"),
    ("> a | b\n- \nc | d\n|---|---|", [False, False, True, True], "lazy-line-lets-empty-item-open"),
    ("> q\nlazy\n<span>\n# h\nA | B\n--- | ---", [False] * 6, "lazy-line-then-html-block"),
    ("- a\nlazy\n<span>\n# h\nA | B\n--- | ---", [False] * 6, "lazy-item-line-then-html-block"),
    ("> > a\n2. x\n<span>\n# h\nA | B\n--- | ---", [False] * 6, "lazy-line-then-ordered-two"),
    ("para\n-\n:-:", [False] * 3, "setext-dash-underline"),
    ("para\n===\n2. a | b\n  |---|---|", [False] * 4, "setext-equals-then-ordered-two"),
    ("> para\n> ===\n> 2. a | b\n>   |---|---|", [False] * 4, "quote-setext-then-ordered-two"),
    ("para\n--\na | b\n|---|---|", [False, False, True, True], "setext-two-dashes"),
    (
        "> a | b\n> |---|---|\n> |\nc | d\n|---|---|",
        [True, True, False, False, False],
        "quote-lone-pipe-then-lazy",
    ),
    (
        "- a | b\n  |---|---|\n  |\nc | d\n|---|---|",
        [True, True, False, False, False],
        "item-lone-pipe-then-lazy",
    ),
    (
        "a | b\n|---|---|\n|\n|---|---|---|\n2. c | d\n   |---|---|",
        [True, True] + [False] * 4,
        "lone-pipe-then-failed-delimiter",
    ),
    (
        "a | b\n|---|---|\n|\nc | d\n|---|---|",
        [True, True, False, True, True],
        "second-table-after-lone-pipe",
    ),
    (
        "a | b\n|---|---|\n    code\nc | d\n|---|---|",
        [True, True, False, True, True],
        "second-table-after-code",
    ),
    ("- > x\n  2. a | b\n  |---|---|", [False] * 3, "item-quote-then-ordered-two"),
    ("- > q | r\n  |---|---|", [False] * 2, "item-quote-then-lazy-delimiter"),
    ("- item\n\x0b\n\n   |---|---|\n--- | ---", [False] * 5, "lazy-line-keeps-item-open"),
    (
        "- item\nlazy\n\n   |---|---|\n   |---|---|\n\x0b",
        [False] * 3 + [True] * 2 + [False],
        "table-in-item-after-lazy-line",
    ),
    ("- a\nlazy\n  b | c\n  |---|---|", [False, False, True, True], "item-table-after-lazy-line"),
    ("- a\nlazy\n<span>\n  b | c\n  |---|---|", [False] * 5, "html-after-lazy-line-closes-item"),
    ("p\n    x | y\n|---|---|", [False, True, True], "indented-continuation-header"),
    ("p\nx | y\n    |---|---|", [False] * 3, "indented-delimiter-is-text"),
    (
        "  a | b\n    x | y\n  |---|---|\n- \n  |---|---|\n|---|---|",
        [False, True, True] + [False] * 3,
        "indented-header-then-empty-item",
    ),
    ("-\ta | b\nx | y\n\ta | b\n  |---|---|", [False] * 4, "tab-gap-sets-item-column"),
    ("-\ta | b\n  |---|---|", [False] * 2, "tab-gap-delimiter-is-lazy"),
    ("-\ta | b\n    |---|---|", [True] * 2, "tab-gap-delimiter-in-item"),
    ("> -\ta | b\n>       |---|---|", [False] * 2, "quote-tab-gap-delimiter-is-code"),
    ("> -\ta | b\n>   |---|---|", [True] * 2, "quote-tab-gap-delimiter-in-item"),
    (">-\ta | b\n>       |---|---|", [True] * 2, "quote-no-space-tab-gap-in-item"),
    (">-\ta | b\n>   |---|---|", [False] * 2, "quote-no-space-tab-gap-is-lazy"),
    ("> a | b\n> \t-\ta | b\n> |---|---|", [False] * 3, "quote-space-tab-item-is-lazy"),
    ("> \t-\ta | b\n\x0b\n:-:", [False] * 3, "quote-space-tab-item-then-lazy-header"),
    (">\t-\ta | b\n>       |---|---|", [True] * 2, "quote-tab-gives-marker-one-column"),
    (">\t-\ta | b\n>      |---|---|", [False] * 2, "quote-tab-item-delimiter-is-code"),
    (">\tx | y\n> |---|---|", [True] * 2, "quote-tab-before-header"),
    ("> para\n>\t  x | y\n> |---|---|", [False, True, True], "quote-tab-continuation-heads-table"),
    ("> \t> a | b\n> --|--", [False] * 2, "quote-tab-nested-quote-is-lazy"),
    (">\t> a | b\n> --|--", [False] * 2, "quote-no-space-tab-nested-quote-is-lazy"),
    ("> \t> a | b\n> \t> --|--", [True] * 2, "quote-tab-nested-quote-table"),
    ("> a | b\n> --|--\n> \t> c", [True, True, False], "quote-tab-nested-quote-ends-table"),
    ("- x\n  >\ta | b\n> |---|---|", [False] * 3, "item-quote-tab-then-outer-quote"),
    ("- x\n\n  >\ta | b\n> |---|---|", [False] * 4, "item-quote-tab-after-blank"),
    ("- x\n  > a | b\n> |---|---|", [False] * 3, "item-quote-then-outer-quote"),
    ("1. x\n   > a | b\n> |---|---|", [False] * 3, "ordered-item-quote-then-outer-quote"),
    ("> - x\n>   > a | b\n> > |---|---|", [False] * 3, "quoted-item-quote-then-outer-quote"),
    ("- x\n > a | b\n> |---|---|", [False, True, True], "shallow-quote-after-item-opens-table"),
    ("- x\n    - y\n    > n\n      a | b\n      |-|-|", [False] * 5, "quote-ends-inner-item"),
    ("1. x\n    1. y\n    > n\n       a | b\n       |-|-|", [False] * 5, "ordered-ends-inner"),
    ("- x\n    - y\n     >n\n      a | b\n      |-|-|", [False] * 5, "deeper-quote-ends-inner"),
    ("- x\n    - y\n    z\n      a | b\n      |-|-|", [False] * 3 + [True] * 2, "lazy-keeps-inner"),
    (">- x\n>\t>\n>\t>a|b\n>>-|-", [False] * 4, "tab-held-quote-bars-its-lines"),
    ("> - x\n> \t>\n> \ta | b\n> -|-", [False] * 4, "tab-held-quote-bars-item-lines"),
    ("- x\n  > q\n  >\n  > a | b\n> |-|-|", [False] * 5, "held-quote-blank-then-outer"),
    ("- x\n  > q\n  > # h\n  > a | b\n> |-|-|", [False] * 5, "held-quote-heading-then-outer"),
    ("- x\n  > q\n\n> > a | b\n> > |-|-|", [False] * 3 + [True] * 2, "quote-after-held-item"),
    ("\x0c\n:-:", [True] * 2, "form-feed-header-cell"),
    ("\u00a0\n:-:", [True] * 2, "nbsp-header-cell"),
    (
        "\x0c\n:-:\n- \n   |---|---|\n--- | ---",
        [True, True] + [False] * 3,
        "form-feed-header-then-empty-item",
    ),
    ("intro\na | b\n---|---\nx | y", [False, True, True, True], "after-para"),
    ("| a | b |\n|---|---|\n\n| x | y |", [True, True, False, False], "blank"),
    ("| a | b |\n|---|---|\n# H\nprose", [True, True, False, False], "heading"),
    ("| a | b |\n|---|---|\n- item\nprose", [True, True, False, False], "list"),
    ("| a | b |\n|---|---|\n```\ncode", [True, True, False, False], "fence"),
    ("| a | b |\n|---|---|\n***\nprose", [True, True, False, False], "break"),
    ("| a |\n|---|\n| x |\n> | y |", [True, True, True, False], "depth"),
    ("prose\n| piped prose", [False, False], "pipe-prose"),
    ("| a | b | c |\n|---|---|", [False, False], "cell-count"),
    ("a \\| b\n---", [False, False], "escaped-pipe"),
    ("    | a |\n    |---|", [False, False], "indented-code"),
    ("Title | x\n---", [False, False], "setext"),
    ("# a | b\n---|---", [False, False], "heading-header"),
    ("| a |\r\n|---|\r\n| x |", [True, True, True], "crlf"),
    ("| a |\r\n|---|\r\n---\r\nx", [True, True, False, False], "crlf-break"),
    ("| a |\n|---|\n<div>\nx", [True, True, False, False], "html-div"),
    ("| a |\n|---|\n</details>\nx", [True, True, False, False], "html-close"),
    ("| a |\n|---|\n<!-- c -->\nx", [True, True, False, False], "html-comment"),
    ("| a |\n|---|\n<b>x</b> | y", [True, True, True], "inline-html-row"),
    ("| a |\n|---|\n```x``` | y", [True, True, True], "backtick-code-row"),
    ("| a |\n|---|\n~~~\nx", [True, True, False, False], "tilde-fence"),
    ("| a |\n|---|\n-\u00a0x | y", [True, True, True], "nbsp-not-list"),
    ("| a |\n|---|\n-x | y", [True, True, True], "dash-without-gap-not-list"),
    ("| a |\n|---|\n1.x | y", [True, True, True], "number-without-gap-not-list"),
    ("Name\n|---|\n| x |", [True, True, True], "one-cell-unpiped-header"),
    ("Name\n:---:\nx", [True, True, True], "one-cell-unpiped-aligned"),
    ("Name\n--:\nx", [True, True, True], "one-cell-right-aligned"),
    ("Name\n---\nx", [False, False, False], "bare-dashes-setext"),
    ("a | b\n    --- | ---\nx | y", [False, False, False], "indented-delimiter"),
    ("| a |\n|---|\n| x |\n<br>\ny | z", [True, True, True, False, False], "html7-ends"),
    ("<br>\nA | B\n--- | ---\nx | y", [False] * 4, "html7-opens-block"),
    (
        "prose\n<br>\nA | B\n--- | ---\nx | y",
        [False, False, True, True, True],
        "html7-no-paragraph-interrupt",
    ),
    ("```\nA | B\n--- | ---\nx | y\n```", [False] * 5, "in-fence"),
    ("~~~\n```\nA | B\n--- | ---\nx | y", [False] * 5, "tilde-not-closed-by-tick"),
    ("````\n```\nA | B\n--- | ---\nx | y", [False] * 5, "shorter-closer"),
    ("```\n``` x\nA | B\n--- | ---\nx | y", [False] * 5, "closer-with-info"),
    (
        "```\ncode\n```\nA | B\n--- | ---\nx | y",
        [False, False, False, True, True, True],
        "after-closed-fence",
    ),
    ("<!--\nA | B\n--- | ---\nx | y\n-->", [False] * 5, "in-comment"),
    ("<!-- c -->\nA | B\n--- | ---", [False, True, True], "one-line-comment-closes"),
    ("<pre>\n\nA | B\n--- | ---\nx | y\n</pre>", [False] * 6, "pre-over-blank"),
    ("<div>\n\nA | B\n--- | ---\nx | y", [False, False, True, True, True], "div-ends-at-blank"),
    ("- A | B\n  --- | ---\n  x | y", [True, True, True], "list-first-line"),
    ("- | a |\n  |---|\n  | x |\n- next | y", [True, True, True, False], "sibling-item-ends-table"),
    (
        "- Item\n\n  | a |\n  |---|\n  | x |\nprose one\nprose two",
        [False, False, True, True, True, False, False],
        "dedent-ends-table",
    ),
    ("- a\n  - b | c\n    --- | ---\n    x | y", [False, True, True, True], "nested-list"),
    ("- item\n\n  ```\n  A | B\n  --- | ---\n  ```", [False] * 6, "fence-in-item"),
    ("  | a |\n  |---|\n| x |", [True, True, True], "indent-two"),
    (
        "- item\n\n  ```\n  > quoted\n  ```\n\n| a |\n|---|\n| x |",
        [False] * 6 + [True] * 3,
        "quote-line-in-list-fence-keeps-fence-open",
    ),
    (
        "- item\n\n  <!--\n  > q\n  A | B\n  --- | ---\n  x | y\n  -->",
        [False] * 8,
        "quote-line-in-list-comment-keeps-comment-open",
    ),
    (
        "> ```\n> > q\n> ```\n\n| a |\n|---|\n| x |",
        [False] * 4 + [True] * 3,
        "deeper-quote-line-in-quoted-fence",
    ),
    (
        "- item\n\n  ```\n  code\n> | a |\n> |---|\n> | x |",
        [False] * 4 + [True] * 3,
        "dedent-closes-list-fence-into-quoted-table",
    ),
    (
        "- item\n\n  <!--\n  note\n> | a |\n> |---|\n> | x |",
        [False] * 4 + [True] * 3,
        "dedent-closes-list-comment-into-quoted-table",
    ),
    ("<!--\nx\n--!>\nA | B\n--- | ---\nx | y", [False] * 6, "bang-close-does-not-end-a-comment"),
    (
        "<!--\nx\n--!>\ny\n-->\nA | B\n--- | ---\nx | y",
        [False] * 5 + [True] * 3,
        "dash-dash-close-ends-a-comment-after-bang-close",
    ),
    (
        "<SCRIPT>\nx\n</Script>\nA | B\n--- | ---\nx | y",
        [False] * 3 + [True] * 3,
        "html-end-tag-matches-any-case",
    ),
    (
        "Reference:\n1. | - | - |\n   |---|---|\n   | a | b |\n   | c | d |",
        [False] + [True] * 4,
        "delimiter-shaped-header-opens-item-after-prose",
    ),
    (
        "Reference:\n> | - | - |\n> |---|---|\n> | a | b |",
        [False] + [True] * 3,
        "delimiter-shaped-header-opens-quote-after-prose",
    ),
]


@pytest.mark.parametrize(
    ("text", "expected"),
    [pytest.param(text, expected, id=case_id) for text, expected, case_id in _TRUTH_TABLE],
)
def test_scanner_truth_table(text: str, expected: list[bool]) -> None:
    assert _scan(text) == expected


# The gate marks a row only when the scanner and the baseline both do. These
# cases are false rows the scanner alone gives and the baseline does not.
_GATE_TABLE: list[tuple[str, list[bool], str]] = [
    ("1. \x0c\n0. ||\n-|-", [False] * 3, "gate-ws-only-item"),
    ("2. \x0c\n    -->\n:-:", [False] * 3, "gate-ws-only-item-indented"),
    (">a|b\n>\t\x0c|-|-", [False] * 2, "gate-form-feed-before-pipe"),
    ("\x0c\n- \x0b|", [False] * 2, "gate-vt-item-after-form-feed"),
    ("</pre>\n2.\n-:", [False] * 3, "gate-closing-pre-tag"),
    ("- > # h\nz\n  ```\ny\n-|", [False] * 5, "gate-item-quote-heading"),
    ("- > # h\nz\n  ```\na | b\n--|--\n  ```", [False] * 6, "gate-item-quote-heading-fence"),
    ("-\n\n  |\n      x|y\n    -|-", [False] * 5, "gate-empty-item-past-blank"),
    (">-\n>\t>\n>\t-\n>\t>a|b\n>>-|-", [False] * 5, "gate-tab-nested-quote"),
    ("> -\n>\t> q\n>\t- x\n> \t> a|b\n>>-|-", [False] * 5, "gate-tab-quote-after-item"),
    ("-\n  > |-|-|\n> -\n>   |-|-|\n> |---|---|", [False] * 5, "gate-dash-after-item-quote"),
    ("- a | b\n  > q\n> -\n>   |-|-|\n  > |-|-|", [False] * 5, "gate-dash-after-item-quote-2"),
    ("- 1. <div>\n  > a|b\n>\t-|-", [False] * 3, "gate-raw-block-ends-on-quote"),
]

# Tables GitHub renders that only the scanner finds. The gate reads them as
# prose: a missed row is the safe side, because the row keeps wrap context.
_GATE_MISSES = {
    "indented-continuation-header",
    "indented-header-then-empty-item",
    "quote-no-space-tab-gap-in-item",
    "quote-tab-gives-marker-one-column",
    "quote-tab-before-header",
    "quote-tab-continuation-heads-table",
    "quote-tab-nested-quote-table",
    "lazy-keeps-inner",
    "form-feed-header-cell",
    "nbsp-header-cell",
    "form-feed-header-then-empty-item",
}


def _gate_expected(expected: list[bool], case_id: str) -> list[bool]:
    return [False] * len(expected) if case_id in _GATE_MISSES else expected


@pytest.mark.parametrize(
    ("text", "expected"),
    [pytest.param(t, _gate_expected(e, i), id=i) for t, e, i in _TRUTH_TABLE + _GATE_TABLE],
)
def test_gate_truth_table(text: str, expected: list[bool]) -> None:
    assert _rows(text) == expected


def test_every_miss_names_a_truth_case() -> None:
    assert _GATE_MISSES <= {case_id for _, _, case_id in _TRUTH_TABLE}


@pytest.mark.parametrize(
    "text",
    [pytest.param(t, id=i) for t, _, i in _TRUTH_TABLE + _GATE_TABLE],
)
def test_gate_marks_only_rows_both_classifiers_mark(text: str) -> None:
    from scripts.validation import citation_tables_baseline

    lines = text.split("\n")
    both = zip(_scan(text), citation_tables_baseline.table_rows(lines), strict=True)
    assert _rows(text) == [scanned and base for scanned, base in both]


def test_one_file_is_classified_once(monkeypatch: pytest.MonkeyPatch) -> None:
    """Repeat calls for one file are lookups, so cost stays linear in its length."""
    calls: list[int] = []
    real = citation_tables._table_rows

    def counting(lines: list[str]) -> list[bool]:
        calls.append(len(lines))
        return real(lines)

    monkeypatch.setattr(citation_tables, "_table_rows", counting)
    lines = ["| a | b |", "|---|---|", *(f"| row {n} | x |" for n in range(5000))]
    assert all(table_row(lines, index) for index in range(len(lines)))
    assert calls == [len(lines)]
    other = ["prose", "| piped prose"]
    assert not table_row(other, 1)
    assert calls == [len(lines), 2]


@pytest.mark.parametrize("marker", ["---", "***", "___"])
def test_a_long_whitespace_run_after_a_break_marker_scans_in_linear_time(marker: str) -> None:
    """Trailing whitespace has one regex owner, so a hostile line cannot backtrack."""
    lines = ["| a |", "|---|", marker + " " * 200_000 + "x"]
    started = time.perf_counter()
    assert table_row(lines, 2)
    # Clock kept: a regex that rescans the blank run. No count sees it: 3,144 to 3,153 steps on a
    # 200,000 blank input, flat from 20,000 up, the cost is inside one regex call. A nested blank
    # repeat in _CELL_PIPE ran past 30 s here, so the clock fails it and a step count cannot.
    assert time.perf_counter() - started < 1.0


def _assert_linear(lines: list[str], index: int) -> None:
    started = time.perf_counter()
    table_row(lines, index)
    # Clock kept: a regex that rescans a hostile line. No count sees it: 3,587 to 6,168 steps on
    # a 100,000 to 200,000 character line, the cost is inside one regex call. A nested blank
    # repeat in the HTML tag pattern ran past 30 s on the whitespace line, so the clock fails it.
    assert time.perf_counter() - started < 1.0


@pytest.mark.parametrize(
    "hostile",
    [
        pytest.param("<a" + " x" * 100_000, id="unclosed-tag-many-attributes"),
        pytest.param("<a" + ' b="c"' * 50_000, id="unclosed-tag-quoted-attributes"),
        pytest.param("<a" + " " * 200_000 + "x", id="tag-whitespace-run"),
        pytest.param("<a " + "x" * 200_000, id="tag-long-name"),
    ],
)
def test_a_hostile_html_tag_line_scans_in_linear_time(hostile: str) -> None:
    """The type 7 tag pattern owns its whitespace, so no input backtracks badly."""
    _assert_linear(["| a |", "|---|", "| x |", hostile], 3)
    _assert_linear(["", hostile], 1)


@pytest.mark.parametrize(
    "hostile",
    [
        pytest.param("- " * 100_000 + "x", id="nested-markers"),
        pytest.param("-" + " " * 200_000 + "x", id="marker-gap-run"),
        pytest.param("1." + "\t" * 100_000 + "x", id="marker-tab-run"),
    ],
)
def test_a_hostile_list_marker_line_scans_in_linear_time(hostile: str) -> None:
    """The marker cap and gap handling keep a long marker line linear."""
    _assert_linear(["| a |", "|---|", hostile], 2)


def _lazy_under_nesting(scale: int) -> Callable[[], None]:
    # 375 * scale nested items and 5000 * scale lazy lines; scale 4 is 1500 and 20000.
    lines = [f"{'  ' * depth}- item {depth}" for depth in range(375 * scale)]
    lines += ["lazy"] * (5_000 * scale)

    def classify() -> None:
        # A fresh list per call: table_row keeps the last list it classified, so a
        # reused list would turn every later call into a lookup.
        table_row(list(lines), 0)

    return classify


def test_lazy_lines_under_deep_nesting_are_classified_in_linear_time() -> None:
    """A lazy line keeps every open item without walking the item stack.

    The check compares two input sizes, so a loaded runner or testmon tracing
    slows both runs alike and the ratio stays put.
    """
    assert_linear_growth(_lazy_under_nesting, label="lazy lines under deep nesting")


def _small_lazy_under_nesting(scale: int) -> Callable[[], None]:
    # 200 * scale nested items and 100 * scale lazy lines: small enough to count every step.
    lines = [f"{'  ' * depth}- item {depth}" for depth in range(200 * scale)]
    lines += ["lazy"] * (100 * scale)

    def classify() -> None:
        # A fresh list per call: table_row keeps the last list it classified.
        table_row(list(lines), 0)

    return classify


def _steps(workload: Callable[[], None]) -> float:
    """Bytecode steps `workload` runs in the module under test and in this file.

    Returns:
        The step count as a float, the unit `assert_linear_growth` compares.
    """
    return float(steps_in(workload, Path(citation_tables.__file__).parent, Path(__file__).parent))


def test_the_lazy_line_check_catches_a_quadratic_item_walk(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Negative control: walking the item stack for every line must fail the check.

    The check reads a step count, not a clock, so a loaded runner cannot change the
    result. The real code grows 4.0x in steps for 4x the input and the walk 11.4x
    (measured 2026-12-06), against a cap of 8x. The first call is the positive control.
    """

    def walking(items: list, indent: int, *, key: Callable) -> int:
        return sum(1 for item in items if key(item) <= indent)

    label = "lazy lines under deep nesting"
    assert_linear_growth(_small_lazy_under_nesting, repeats=1, label=label, clock=_steps)
    monkeypatch.setattr(citation_tables, "bisect_right", walking)
    with pytest.raises(AssertionError, match=f"{label} grew"):
        assert_linear_growth(_small_lazy_under_nesting, repeats=1, label=label, clock=_steps)
