"""Both ``name=value`` redactors keep the text around a credential, and stay fast."""

from __future__ import annotations

import time
from typing import TYPE_CHECKING

import pytest

from scripts.failure_classifier.workarounds import redact_text
from tests.redaction_test_helpers import (
    OTHER,
    REDACTORS,
    VALUE,
    expect,
    expect_masked,
    sink_text,
)

if TYPE_CHECKING:
    from collections.abc import Callable

GROWTH = 4
# Linear work grows by GROWTH, quadratic work by its square. The limit is between them.
MAX_GROWTH = 10
ATTEMPTS = 3
NOISE_FLOOR_SECONDS = 0.01
# ``redact_text`` reads 20,000 characters at most, so its large text must be shorter than that.
SIZED_REDACTORS = [
    pytest.param(sink_text, 15_000, id="redact_ci_sink"),
    pytest.param(redact_text, 4_900, id="redact_text"),
]
MAX_SECONDS = 2
NEXT_LINES = (
    '\nINFO user "bob" ok\n  File "app.py", line 3\necho \\"done\\" now\n{"log": "ok"}\nexit 1\n'
)


def _seconds(redactor: Callable[[str], str], text: str) -> float:
    """Measure the processor time, so other processes on the machine count less.

    Returns:
        The seconds of one run.
    """
    start = time.process_time()
    redactor(text)
    return time.process_time() - start


def _expect_growth(redactor: Callable[[str], str], small: str, large: str, limit: int) -> None:
    """Fail if ``large`` takes more than ``limit`` times as long as ``small`` in each attempt.

    A busy machine can change its speed between two runs, so one good attempt is enough.
    """
    for _ in range(ATTEMPTS):
        before, after = _seconds(redactor, small), _seconds(redactor, large)
        if after <= max(before, NOISE_FLOOR_SECONDS) * limit:
            return
    pytest.fail(f"{after:.2f} seconds, against {before:.2f} for the first text")


def _expect_fast(redactor: Callable[[str], str], text: str) -> None:
    if all(_seconds(redactor, text) > MAX_SECONDS for _ in range(ATTEMPTS)):
        pytest.fail(f"more than {MAX_SECONDS} seconds for {len(text)} characters")


@pytest.mark.parametrize("text", ["icon \ue000 next", "C:\\dir icon \ue000 next"])
def test_a_private_use_character_stays(text: str) -> None:
    expect(redact_text(text), text)


@pytest.mark.parametrize(
    "line",
    [
        r'print("\nToken: " + tok)',
        r"print('\nPassword: ')",
        rf'out\ntoken: "{VALUE}".',
        rf'{{"log":"login\npassword=\"{VALUE}\"."}}',
        rf"x\npassword=\"{VALUE}...[truncated]",
        r're.compile("\npassword=(")',
        rf"x\npassword=[{VALUE}",
        rf'{{"msg": "deploy\nexport DB_PASSWORD=\"{VALUE}\""}}',
        rf'out\ntoken="{VALUE} cut',
        f'x\\npassword:\n  "{VALUE} two',
    ],
)
def test_the_sink_keeps_the_lines_after_a_value_with_no_end(line: str) -> None:
    cleaned = sink_text(line + NEXT_LINES)

    expect_masked(cleaned)
    expect(cleaned[-len(NEXT_LINES) :], NEXT_LINES)


@pytest.mark.parametrize("line", [r'echo "password=\""', rf"x\npassword=\"{VALUE} cut"])
def test_text_keeps_the_lines_after_a_quote_with_no_partner(line: str) -> None:
    next_lines = '\nline 2\necho \\"done\\" now\nexit 1\n'
    cleaned = redact_text(line + next_lines)

    expect_masked(cleaned)
    expect(cleaned[-len(next_lines) :], next_lines)


@pytest.mark.parametrize(
    "text",
    [
        f"x\\npassword=({OTHER}\nx\\npassword=(a {VALUE})\nx\\npassword=({OTHER}",
        f"x\\npassword=({OTHER}\nx\\npassword=(\n{VALUE}\n)\n",
        f'x\\npassword="a"b\n{VALUE}"\n',
        f'x\\npassword=\\"a\\"b\n{VALUE}\\"\n',
        f"x\\npassword=[a,\\npassword=[{OTHER}\n{VALUE}]\n",
        f'x\\npassword="{OTHER} token=y {VALUE}"',
        f'x\\npassword="{OTHER}\n{VALUE}"\nmsg "q" ok',
        "x\\npassword=[ \n" * 8 + f"x\\npassword: |\n  {VALUE}\n",
    ],
)
def test_the_sink_masks_a_value_that_closes_on_a_later_line(text: str) -> None:
    expect_masked(sink_text(text))


def test_text_keeps_the_lines_after_a_name_inside_a_value() -> None:
    next_lines = '\nINFO user "bob" ok\nexit 1\n'
    cleaned = redact_text(rf'a\b password="{OTHER} token={VALUE}"' + next_lines)

    expect_masked(cleaned)
    expect(cleaned[-len(next_lines) :], next_lines)


@pytest.mark.parametrize("redactor", REDACTORS)
def test_text_around_an_escaped_value_stays(redactor: Callable[[str], str]) -> None:
    cleaned = redactor(rf"first\npassword={VALUE}\nmy_token={OTHER} last")

    expect_masked(cleaned)
    expect((cleaned.startswith(r"first\npassword="), cleaned[-5:]), (True, " last"))


@pytest.mark.parametrize("redactor", REDACTORS)
@pytest.mark.parametrize(
    "text",
    [
        r"first\nsecond line\n",
        r"C:\new\table\readme.txt",
        r"{\"name\": \"two words\"}",
        r"the token\nis not here",
    ],
)
def test_escaped_text_without_a_credential_stays(redactor: Callable[[str], str], text: str) -> None:
    expect(redactor(text), text)


@pytest.mark.parametrize(
    "text",
    [
        "Authorization: Basic YWxpY2U6 next",
        "authorization=Bearer abcdefgh next",
        "Bearer abcdefgh next",
        "see ghp_" + "a1" * 12 + " next",
        "https://user:pass@host/path",
        "run --token abc --name x",
        "password='two\nlines' next",
        "API_KEY=abc; echo done",
        "API_KEY=ghp_" + "a1" * 12 + "!tail next",
        "mail someone@example.com next",
        "x_ghs_" + "b2" * 12 + " next",
        "sha " + "0f" * 16 + " next",
        'password="ghp_' + "a1" * 12 + ' tail" next',
    ],
)
def test_a_backslash_elsewhere_does_not_change_the_plain_rules(text: str) -> None:
    masked = redact_text(text)

    expect(masked.count("[redacted]"), 1)
    expect(redact_text(text + " \\"), masked + " \\")


@pytest.mark.parametrize(
    "text",
    [
        r"gh auth login --with-token\nTraceback (most recent call last)",
        r"gh auth login --with-token\r\nstep two failed",
        r"gh auth login --with-token --json x\n",
        r"{\\\"log\\\": \\\"login --with-token\\\nTraceback\\\"}",
        r"gh auth login --with-token\t\u000a\"step two failed\" next",
        'C:\\x --with-token \n{"msg": "line two"}\nline 3',
    ],
)
def test_a_flag_with_no_value_keeps_the_next_line(text: str) -> None:
    expect(redact_text(text), text)


@pytest.mark.parametrize(
    "unit",
    [
        r"password=x\n",
        r"DB_HOST=h\npassword=x\nPATH=/bin\n",
        r"{\"password\":\"x\"}",
        r"password=\"x",
        r"password=x\na",
        r"\n",
        r"\u0061",
        "\\",
        "password\\",
        r"\npassword=[",
        r"\npassword=|x ",
        r"\npassword=\"x",
        r"\nAuthorization: Basic a",
        r"\npassword=a",
        r"\npassword=a\"b",
        r"\npassword=[redacted: ",
        r"\token=''",
        "authorization=a",
        "x\\npassword=(\n",
        "x\\npassword={\n",
        r"--token\t",
        'x\\npassword=\\"a\n',
    ],
)
@pytest.mark.parametrize("prefix", ["", "password=", "password=[", r"\ntoken"])
@pytest.mark.parametrize(("redactor", "small_chars"), SIZED_REDACTORS)
def test_the_time_grows_with_the_text(
    redactor: Callable[[str], str], small_chars: int, prefix: str, unit: str
) -> None:
    small, large = (
        prefix + unit * (chars // len(unit)) for chars in (small_chars, small_chars * GROWTH)
    )

    _expect_growth(redactor, small, large, MAX_GROWTH)


@pytest.mark.parametrize("unit", ["\\", r"\""])
def test_the_time_grows_with_a_run_before_a_value(unit: str) -> None:
    small, large = (
        unit * (chars // len(unit)) + " password=x" for chars in (4_900, 4_900 * GROWTH)
    )

    _expect_growth(redact_text, small, large, MAX_GROWTH)


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        (r'x\n"token=\n[b]', r'x\n"token=***'),
        (r'x\npassword="a "b" c d', r'x\npassword="***" c d'),
    ],
)
def test_the_sink_masks_a_value_on_one_line_once(text: str, expected: str) -> None:
    expect(sink_text(text), expected)


@pytest.mark.parametrize("redactor", REDACTORS)
def test_the_text_after_two_quotes_around_a_value_stays(redactor: Callable[[str], str]) -> None:
    cleaned = redactor(rf"x \n password=\\\\\\\"{VALUE}\\\\\\\"\\\"\" next")
    expect_masked(cleaned)
    expect(cleaned[-5:], " next")


@pytest.mark.parametrize("rest", [', "n": 1}', ",\n 'n': 1}", "}", " ]", "\n", ""])
@pytest.mark.parametrize("quote", ['"', "'"])
def test_the_sink_keeps_the_text_after_a_value_that_ends_in_a_backslash(
    quote: str, rest: str
) -> None:
    before = rf'{{"cwd": "C:\\work", "password": {quote}'
    expect(sink_text(rf"{before}{VALUE}\\{quote}{rest}"), f"{before}***{quote}{rest}")


@pytest.mark.parametrize("end", [" ", "\n"])
def test_the_sink_reads_many_quote_depths_as_fast_as_one(end: str) -> None:
    def values(depths: list[int]) -> str:
        return "".join((r"x\npassword=" + "\\" * depth + '"X' + end) * 8 for depth in depths)

    _expect_growth(sink_text, values([150] * 301), values(list(range(301))), 2)


@pytest.mark.parametrize("redactor", REDACTORS)
def test_many_quote_depths_stay_fast(redactor: Callable[[str], str]) -> None:
    text = "".join(r"\npassword=" + "\\" * depth + '\\"X' for depth in range(1, 170))

    _expect_fast(redactor, text)


@pytest.mark.parametrize("before", ["", r"a\n"])
def test_the_sink_reads_a_long_run_of_backslashes_once(before: str) -> None:
    text = f"{before}password=[" + "\\" * 32_000

    _expect_fast(sink_text, text)


@pytest.mark.parametrize(
    ("redactor", "mask"),
    [(sink_text, "***"), (redact_text, "[redacted]")],
    ids=["redact_ci_sink", "redact_text"],
)
def test_plain_text_keeps_the_output_it_had(redactor: Callable[[str], str], mask: str) -> None:
    text = f"user=a password={VALUE} host=b\nname: c\n"

    expect(redactor(text), f"user=a password={mask} host=b\nname: c\n")
