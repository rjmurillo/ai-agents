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

SMALL_REPEAT = 1000
GROWTH = 4
# Linear work grows by GROWTH, quadratic work by its square. The limit is between them.
MAX_GROWTH = 10
NOISE_FLOOR_SECONDS = 0.05
MAX_SECONDS = 2


def test_a_private_use_character_in_plain_text_stays() -> None:
    expect(redact_text("icon \ue000 next"), "icon \ue000 next")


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
    ],
)
@pytest.mark.parametrize("prefix", ["", "password=", "password=["])
@pytest.mark.parametrize("redactor", REDACTORS)
def test_the_time_grows_with_the_text(
    redactor: Callable[[str], str], prefix: str, unit: str
) -> None:
    def seconds(repeat: int) -> float:
        text = prefix + unit * repeat
        runs = []
        for _ in range(3):
            start = time.perf_counter()
            redactor(text)
            runs.append(time.perf_counter() - start)
        return min(runs)

    small = max(seconds(SMALL_REPEAT), NOISE_FLOOR_SECONDS)
    large = seconds(SMALL_REPEAT * GROWTH)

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


@pytest.mark.parametrize("redactor", REDACTORS)
def test_plain_text_keeps_the_output_it_had(redactor: Callable[[str], str]) -> None:
    text = f"user=a password={VALUE} host=b\nname: c\n"

    expect(redactor(text).replace("[redacted]", "***"), "user=a password=*** host=b\nname: c\n")
