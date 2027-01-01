"""The URL rule of ``redact_ci_sink`` stays fast: its time grows with the length of the text."""

from __future__ import annotations

import time

import pytest

from scripts.redact_secrets import redact_ci_sink
from tests.redaction_test_helpers import expect

MAX_SECONDS = 2.0
LENGTH = 32_000
# Parts that fill a long text in the timing test.
UNITS = [
    '"https://h",',
    '"https://h";',
    '"https://h:1/p",',
    "https://h:1/,",
    "https://h:80,token=",
    '{"u":"https://h","v":"b"},',
    "\"'",
    '"',
    r"\n",
    "a",
    "a.",
    "a-",
    ",a",
    "a://b:1/",
    "a://b:1,token=",
    "https://h:1&token=a@",
    "https://h:1|token=a@",
    "https://h/?token=",
    "https://h:1;x=",
    r"\u000a",
    r"\u000ax",
    "?a",
    "\\",
    '{"u":"https://h","v":"p!@q"} ',
    '"https://h","a@password= ',
]


def _seconds(text: str, *, names_on: bool = False) -> float:
    begin = time.process_time()
    redact_ci_sink(text, redact_assignments=names_on)
    return time.process_time() - begin


@pytest.mark.parametrize("start", ["https://h:", "", '"https://h",', '"https://h:1/'])
@pytest.mark.parametrize("end", ["a!@b", 'n"a!@b"', '","a!@b"'])
@pytest.mark.parametrize("unit", UNITS)
def test_the_time_stays_short_for_many_equal_parts(unit: str, end: str, start: str) -> None:
    text = start + unit * (LENGTH // len(unit)) + end

    expect(_seconds(text) < MAX_SECONDS, expected=True)


def test_the_time_stays_short_for_quotes_that_do_not_close() -> None:
    text = "".join("'https://h'," + "\\" * count + '"a@' for count in range(280))

    expect(_seconds(text) < MAX_SECONDS, expected=True)


@pytest.mark.parametrize("names", ["token=[]", 'token="a",', "token=a ", "token="])
def test_the_time_stays_short_for_many_names_after_many_urls(names: str) -> None:
    """After some quotes that do not close, each value goes on to the end of the line."""
    quotes = "".join('"https://h",' + "\\" * count + '"x@ ' for count in range(1, 10))
    urls = '"a://h","x@' * (LENGTH // 11)

    text = quotes + urls + names * (LENGTH // len(names))

    expect(_seconds(text, names_on=True) < MAX_SECONDS, expected=True)


@pytest.mark.parametrize("names_on", [True, False])
@pytest.mark.parametrize(
    ("unit", "end"),
    [
        ('https://h,password="a@b ', '" x'),
        ('"https://h",\'x@', "' z"),
        ('"https://h",\'x@ ', "', end"),
        ('"https://h",\'x@ token=[ ', "' z"),
        ('"https://h",', "x@a=b"),
        ('"https://h",\'x@ \\n token=a ', "' token=[z z]"),
        ('"https://h",\'x@ \\ntoken=a ', "token=[ ' z"),
    ],
)
def test_the_time_stays_short_for_a_closing_quote_far_away(
    unit: str, end: str, *, names_on: bool
) -> None:
    text = unit * (LENGTH // len(unit)) + end

    expect(_seconds(text, names_on=names_on) < MAX_SECONDS, expected=True)


def test_the_time_stays_short_for_values_that_end_in_turn_near_and_far() -> None:
    quotes = "".join('"https://h",' + "\\" * count + '"x@ ' for count in range(1, 10))
    urls = '"https://h","u@ "https://h",u@z, ' * 500

    expect(_seconds(quotes + urls + "token=x " * 2_000, names_on=True) < MAX_SECONDS, expected=True)
