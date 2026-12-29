r"""Both ``name=value`` redactors mask a credential in escaped text.

A JSON log holds a line break as a backslash and an ``n``, and a quote as a backslash and a
quote. A credential on such a line must be masked as on a real line. Each secret here is
made up.
"""

from __future__ import annotations

import json
import time
from typing import TYPE_CHECKING, TypeVar

import pytest

from scripts.failure_classifier.workarounds import redact_text
from scripts.redact_secrets import redact_ci_sink

if TYPE_CHECKING:
    from collections.abc import Callable

T = TypeVar("T")

VALUE = "Xk9vvTail"
OTHER = "Qa1zzHead"
NAMES = ["my_client_secret", "db_password", "API_KEY", "token"]
REDACTORS = [
    pytest.param(lambda text: redact_ci_sink(text).text, id="redact_ci_sink"),
    pytest.param(redact_text, id="redact_text"),
]
SMALL_REPEAT = 1000
GROWTH = 4
# Linear work grows by GROWTH, quadratic work by its square. The limit is between them.
MAX_GROWTH = 10
NOISE_FLOOR_SECONDS = 0.05
MAX_SECONDS = 2


def _expect(actual: T, expected: T) -> None:
    if actual != expected:
        pytest.fail(f"got {actual!r}, expected {expected!r}")


def _expect_masked(cleaned: str) -> None:
    _expect([part for part in (VALUE, OTHER) if part in cleaned], [])


def _escape(text: str, times: int) -> str:
    """Escape ``text`` as the body of a JSON string, ``times`` times.

    Returns:
        The escaped text, without the outer quotes.
    """
    for _ in range(times):
        text = json.dumps(text)[1:-1]
    return text


@pytest.mark.parametrize("redactor", REDACTORS)
@pytest.mark.parametrize("name", NAMES)
@pytest.mark.parametrize("times", [1, 2, 3])
@pytest.mark.parametrize(
    "line",
    [
        "a\n{name}={secret}",
        "a\r\n{name}={secret}",
        "a\t{name}={secret}",
        "a\n{name}: {secret}\nb",
        "a\n  - {name}: {secret}",
        '{{"{name}": "{secret}"}}',
        '{{"{name}":"{secret}","user":"b"}}',
        '{{"{name}": "two {secret}"}}',
        '{{"{name}": "a\\"b {secret}"}}',
        '{{\n  "a": 1,\n  "{name}": "two {secret}"\n}}',
        "{name}='two {secret}'",
    ],
)
def test_an_escaped_line_does_not_show_the_value(
    redactor: Callable[[str], str], name: str, times: int, line: str
) -> None:
    text = _escape(line.format(name=name, secret=VALUE), times)

    _expect_masked(redactor(text))


@pytest.mark.parametrize("redactor", REDACTORS)
@pytest.mark.parametrize("times", [1, 2])
@pytest.mark.parametrize("scheme", ["Basic", "Bearer", "token"])
@pytest.mark.parametrize(
    "line", ["a\nAuthorization: {scheme} {secret}", '{{"Authorization": "{scheme} {secret}"}}']
)
def test_an_escaped_authorization_header_is_masked(
    redactor: Callable[[str], str], times: int, scheme: str, line: str
) -> None:
    text = _escape(line.format(scheme=scheme, secret=VALUE), times)

    _expect_masked(redactor(text))


@pytest.mark.parametrize("redactor", REDACTORS)
@pytest.mark.parametrize("times", [1, 2])
@pytest.mark.parametrize(
    "lines",
    [
        "password={other}\nmy_token: {secret}",
        "password={other}\nmy_token : {secret}",
        "password={other}\nb\nc\nspring.my_token: {secret}",
        'password={other}\n"my_token": "two {secret}"',
        'password={other}\n{{"my_token": "two {secret}"}}',
        'password="{other}"\nmy_token: {secret}',
        'password="{other}"\r\n"my_token" : {secret}',
        'password: "two {other}"\n"my_token" = "{secret}"',
        '{{"password":"{other}","my_token": "two {secret}"}}',
        "Authorization: Basic {other}\nmy_token: {secret}",
        "password={other}\nAuthorization: Basic {secret}",
        "password=\nmy_token: {secret}",
        "x\npassword:\n  {secret}",
        "password={other}\nmy_token\t: {secret}",
        'password="{other}"\nx "my_token" : {secret}',
        "Authorization: Basic {other}\n{{my_token='{secret}'",
        "Authorization: Basic {other}\n\nmy_token = 'two {secret}'",
        "password={other}\n" + "b" * 100 + "_my_token: {secret}",
    ],
)
def test_the_value_of_one_line_does_not_hide_the_name_on_the_next(
    redactor: Callable[[str], str], times: int, lines: str
) -> None:
    """A value that takes the next name with it leaves the next value with no name."""
    text = _escape(lines.format(other=OTHER, secret=VALUE), times)

    _expect_masked(redactor(text))


@pytest.mark.parametrize("redactor", REDACTORS)
@pytest.mark.parametrize(
    "text",
    [
        rf"password=ab\n{VALUE}",
        rf"password=ab\nsecret{VALUE}",
        rf"password=ab\{VALUE}",
        rf"password=ab\n{VALUE}\nmy_token=b",
        rf"password=ab\n{VALUE} token=b",
        rf"password=ab\n{VALUE}token=b",
        rf"password=\"ab\"\\new{VALUE}",
        rf"password=ab\n{VALUE};token=b",
        rf"password=ab\n{VALUE}&token=b",
        rf'{{"Proxy-Authorization":"Basic{VALUE}"}}',
    ],
)
def test_a_backslash_in_a_value_does_not_end_it(redactor: Callable[[str], str], text: str) -> None:
    _expect_masked(redactor(text))


def test_the_sink_masks_all_of_a_quoted_proxy_header() -> None:
    text = f'{{"Proxy-Authorization":"Basic user:{VALUE}"}}'

    _expect_masked(redact_ci_sink(text).text)


@pytest.mark.parametrize("scheme", ["Basic", "token"])
@pytest.mark.parametrize("escape", [r"\n", r"\\n", r"\t", r"\u000a"])
def test_the_sink_masks_an_escaped_header_with_no_assignment_scan(escape: str, scheme: str) -> None:
    text = f"a{escape}Authorization: {scheme} {VALUE}"

    _expect_masked(redact_ci_sink(text, redact_assignments=False).text)


@pytest.mark.parametrize("redactor", REDACTORS)
@pytest.mark.parametrize("before", ["dir\\", r"a\f", r"a\b"])
def test_a_name_after_any_backslash_is_found(redactor: Callable[[str], str], before: str) -> None:
    _expect_masked(redactor(f"{before}password={VALUE}"))


@pytest.mark.parametrize("redactor", REDACTORS)
def test_an_escaped_quote_can_hold_a_real_line_break(redactor: Callable[[str], str]) -> None:
    _expect_masked(redactor(f'{{\\"password\\": \\"{OTHER}\n{VALUE}\\"}}'))


@pytest.mark.parametrize(
    "text",
    [
        rf"password=prefix\"two {VALUE}\"",
        rf"a\npassword=prefix\"two {OTHER}\"and\"two {VALUE}\"",
        rf"password={OTHER}\\\"two {VALUE}\\\"",
    ],
)
def test_an_escaped_quote_can_open_inside_a_value(text: str) -> None:
    _expect_masked(redact_text(text))


@pytest.mark.parametrize("redactor", REDACTORS)
@pytest.mark.parametrize("scheme", ["Basic", "Bearer", "token"])
@pytest.mark.parametrize("gap", [r"\t", r"\t ", r" \t", r"\n  ", r"\\t "])
def test_an_escaped_space_can_follow_the_scheme(
    redactor: Callable[[str], str], gap: str, scheme: str
) -> None:
    _expect_masked(redactor(rf"a\nAuthorization: {scheme}{gap}{VALUE}"))
    _expect_masked(redactor(rf"a\nmy_token: {scheme}{gap}{VALUE}"))
    _expect_masked(redactor(rf"a Authorization: {scheme}{gap}{VALUE} b"))


@pytest.mark.parametrize("redactor", REDACTORS)
@pytest.mark.parametrize(
    "line",
    [
        "a\nAuthorization: Bearer\npassword: {secret}",
        'Authorization: token \nmy_token="{secret}"',
        "Authorization: Basic\tpassword : {secret}",
        "a\nAuthorization: Bearer\nmy_client_secret = {secret}",
        "a\nAuthorization: Basic\t Bearer {secret}",
    ],
)
def test_a_header_does_not_hide_the_name_after_it(
    redactor: Callable[[str], str], line: str
) -> None:
    _expect_masked(redactor(_escape(line.format(secret=VALUE), 1)))


@pytest.mark.parametrize("redactor", REDACTORS)
def test_an_escaped_value_of_punctuation_is_masked(redactor: Callable[[str], str]) -> None:
    cleaned = redactor(r"{\"my_client_secret\": \"&|;<>\"}")

    _expect(cleaned.count("&|;<>"), 0)


def test_a_private_use_character_in_plain_text_stays() -> None:
    _expect(redact_text("icon \ue000 next"), "icon \ue000 next")


def test_a_header_inside_a_url_is_masked_to_its_end() -> None:
    _expect_masked(redact_text(f"https://u:Authorization={OTHER}@host/?session={VALUE}"))


@pytest.mark.parametrize("times", [1, 2, 3])
@pytest.mark.parametrize("quote", ['"', "'"])
def test_the_sink_keeps_the_lines_after_an_escaped_quoted_value(quote: str, times: int) -> None:
    text = _escape(f"a\npassword={quote}two {VALUE}{quote}\nINFO start\nINFO end", times)
    cleaned = redact_ci_sink(text).text

    _expect_masked(cleaned)
    last_lines = _escape("\nINFO start\nINFO end", times)
    _expect(cleaned[-len(last_lines) :], last_lines)


def test_the_sink_masks_a_nested_value_on_an_escaped_line() -> None:
    text = _escape(f'password="{OTHER}"\nx token:{{"k" : {VALUE}}}', 1)

    _expect_masked(redact_ci_sink(text).text)


@pytest.mark.parametrize("redactor", REDACTORS)
def test_a_cut_escaped_value_is_masked_to_the_end(redactor: Callable[[str], str]) -> None:
    _expect_masked(redactor(rf"{{\"password\": \"{OTHER} and {VALUE}"))


def test_a_flag_on_an_escaped_line_is_masked() -> None:
    texts = [
        rf"a\n--password {VALUE}",
        rf"a\n--password = \"two {VALUE}\"",
        rf"run --password \"two {VALUE}\"",
        rf"a\n--password \t-{VALUE}",
    ]

    _expect([text for text in texts if VALUE in redact_text(text)], [])


@pytest.mark.parametrize("redactor", REDACTORS)
def test_text_around_an_escaped_value_stays(redactor: Callable[[str], str]) -> None:
    cleaned = redactor(rf"first\npassword={VALUE}\nmy_token={OTHER} last")

    _expect_masked(cleaned)
    _expect((cleaned.startswith(r"first\npassword="), cleaned[-5:]), (True, " last"))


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
    _expect(redactor(text), text)


@pytest.mark.parametrize("redactor", REDACTORS)
def test_a_key_block_and_a_url_password_stay_masked(redactor: Callable[[str], str]) -> None:
    key = f"-----BEGIN RSA PRIVATE KEY-----\n{VALUE}\n-----END RSA PRIVATE KEY-----"
    url = f"https://user:a&{VALUE}@host/"

    _expect_masked(redactor(rf"a\nprivate_key={key}"))
    _expect_masked(redactor(rf"a\ntoken={url}"))


@pytest.mark.parametrize("redactor", REDACTORS)
def test_a_second_run_changes_nothing(redactor: Callable[[str], str]) -> None:
    cleaned = redactor(rf"a\npassword={VALUE}\n{{\"my_token\": \"two {OTHER}\"}}")

    _expect(redactor(cleaned), cleaned)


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

    _expect(redactor(text).replace("[redacted]", "***"), "user=a password=*** host=b\nname: c\n")
