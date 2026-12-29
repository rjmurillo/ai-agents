"""Both ``name=value`` redactors keep the text around a credential, and stay fast."""

from __future__ import annotations

import time
from typing import TYPE_CHECKING

import pytest

from scripts.failure_classifier.workarounds import redact_text
from scripts.redact_secrets import redact_ci_sink
from tests.redaction_test_helpers import OTHER, REDACTORS, VALUE, expect, expect_masked

if TYPE_CHECKING:
    from collections.abc import Callable

GROWTH = 4
# Linear work grows by GROWTH, quadratic work by its square. The limit is between them.
MAX_GROWTH = 10
NOISE_FLOOR_SECONDS = 0.01
# ``redact_text`` reads 20,000 characters at most, so its large text must be shorter than that.
SIZED_REDACTORS = [
    pytest.param(lambda text: redact_ci_sink(text).text, 15_000, id="redact_ci_sink"),
    pytest.param(redact_text, 4_900, id="redact_text"),
]
MAX_SECONDS = 2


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
    ],
)
def test_the_sink_keeps_the_lines_after_a_value_with_no_end(line: str) -> None:
    next_lines = "\nERROR step 3 failed\nexit 1\n"
    cleaned = redact_ci_sink(line + next_lines).text

    expect_masked(cleaned)
    expect(cleaned[-len(next_lines) :], next_lines)


@pytest.mark.parametrize(
    "text",
    [
        f"x\\npassword=({OTHER}\nx\\npassword=(a {VALUE})\nx\\npassword=({OTHER}",
        f"x\\npassword=({OTHER}\nx\\npassword=(\n{VALUE}\n)\n",
        f'x\\npassword="a"b\n{VALUE}"\n',
        f'x\\npassword=\\"a\\"b\n{VALUE}\\"\n',
    ],
)
def test_the_sink_masks_a_value_that_closes_on_a_later_line(text: str) -> None:
    expect_masked(redact_ci_sink(text).text)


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


@pytest.mark.parametrize("redactor", REDACTORS)
def test_a_second_run_changes_nothing(redactor: Callable[[str], str]) -> None:
    cleaned = redactor(rf"a\npassword={VALUE}\n{{\"my_token\": \"two {OTHER}\"}}")

    expect(redactor(cleaned), cleaned)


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
        'x\\npassword=\\"a\n',
    ],
)
@pytest.mark.parametrize("prefix", ["", "password=", "password=[", r"\ntoken"])
@pytest.mark.parametrize(("redactor", "small_chars"), SIZED_REDACTORS)
def test_the_time_grows_with_the_text(
    redactor: Callable[[str], str], small_chars: int, prefix: str, unit: str
) -> None:
    def seconds(chars: int) -> float:
        text = prefix + unit * (chars // len(unit))
        runs = []
        for _ in range(3):
            start = time.perf_counter()
            redactor(text)
            runs.append(time.perf_counter() - start)
        return min(runs)

    small = max(seconds(small_chars), NOISE_FLOOR_SECONDS)
    large = seconds(small_chars * GROWTH)

    if large > small * MAX_GROWTH:
        pytest.fail(f"{large:.2f} seconds for {GROWTH} times the text, {small:.2f} before")


@pytest.mark.parametrize("redactor", REDACTORS)
def test_many_quote_depths_stay_fast(redactor: Callable[[str], str]) -> None:
    text = "".join(r"\npassword=" + "\\" * depth + '\\"X' for depth in range(1, 170))

    start = time.perf_counter()
    redactor(text)
    seconds = time.perf_counter() - start

    if seconds > MAX_SECONDS:
        pytest.fail(f"{seconds:.2f} seconds for {len(text)} characters")


@pytest.mark.parametrize("before", ["", r"a\n"])
def test_the_sink_reads_a_long_run_of_backslashes_once(before: str) -> None:
    text = f"{before}password=[" + "\\" * 32_000

    start = time.perf_counter()
    redact_ci_sink(text)
    seconds = time.perf_counter() - start

    if seconds > MAX_SECONDS:
        pytest.fail(f"{seconds:.2f} seconds for {len(text)} characters")


@pytest.mark.parametrize(
    ("redactor", "mask"),
    [(lambda text: redact_ci_sink(text).text, "***"), (redact_text, "[redacted]")],
    ids=["redact_ci_sink", "redact_text"],
)
def test_plain_text_keeps_the_output_it_had(redactor: Callable[[str], str], mask: str) -> None:
    text = f"user=a password={VALUE} host=b\nname: c\n"

    expect(redactor(text), f"user=a password={mask} host=b\nname: c\n")
