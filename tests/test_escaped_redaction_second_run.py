"""Text that already has a mask: what a redactor keeps after the mask, and what it still masks.

Both redactors read an escaped line break the same way.
"""

from __future__ import annotations

import json
from typing import TYPE_CHECKING

import pytest

from scripts import redact_secrets
from scripts.failure_classifier import workarounds
from scripts.failure_classifier.workarounds import redact_text
from tests.redaction_test_helpers import OTHER, REDACTORS, VALUE, expect, expect_masked

if TYPE_CHECKING:
    from collections.abc import Callable


@pytest.mark.parametrize("redactor", REDACTORS)
def test_a_second_run_changes_nothing(redactor: Callable[[str], str]) -> None:
    fields = rf"{{\"my_token\": \"two {OTHER}\", \"password\": \"{VALUE}\", \"user\": \"b c\"}}"
    cleaned = redactor(rf"a\npassword={VALUE}\n{fields}")

    expect_masked(cleaned)
    expect(cleaned[-len(r"\", \"user\": \"b c\"}") :], r"\", \"user\": \"b c\"}")
    expect(redactor(cleaned), cleaned)


@pytest.mark.parametrize("value", [r"\"two words\"", r"\"word\"", r"\"a\\\"b c\""])
def test_a_second_run_keeps_the_text_after_a_quoted_value(value: str) -> None:
    cleaned = redact_text(rf"password={value} then \"b c\" end")

    expect(cleaned, r"password=\"[redacted]\" then \"b c\" end")
    expect(redact_text(cleaned), cleaned)


@pytest.mark.parametrize(
    ("before", "value", "after"),
    [
        ("password=", rf"\"{VALUE}\"", "\nError: text stays"),
        ("API_KEY=", rf"\"{VALUE} words\"", "\nExit code 1"),
        ("password=", rf"\"a {VALUE}\"", "\r\nERROR disk full"),
        ("run --password=", rf"\"a {VALUE}\"", r",\"user\":\"bob\"}"),
        ('{"log":"token=', rf"\"a {VALUE}\"", r"\nstep \"two\" ok"),
        (r"{\"log\":\"token=", rf"\\\"a {VALUE}\\\"", r"\\nstep \\\"two\\\" ok"),
    ],
)
def test_a_second_run_keeps_the_text_after_the_quotes(before: str, value: str, after: str) -> None:
    cleaned = redact_text(before + value + after)
    quote = value[: value.index('"') + 1]

    expect(cleaned, f"{before}{quote}[redacted]{quote}{after}")
    expect(redact_text(cleaned), cleaned)


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        (
            r"API_KEY=\"\", --env prod\nstep \"two\" ok",
            r"API_KEY=[redacted] --env prod\nstep \"two\" ok",
        ),
        (rf"DB_PASSWORD=\"{VALUE}\"\nunknown \"b\" ok", r"DB_PASSWORD=[redacted] \"b\" ok"),
        (
            rf"API_KEY={VALUE}\npath=\"a b\"\nstep \"two\" ok",
            r"API_KEY=[redacted]\nstep \"two\" ok",
        ),
        (r"password: \"\",path:\"x,y\" \"b\" ok", r"password: [redacted] \"b\" ok"),
        (rf'token=\"{VALUE}\",token="{VALUE}" \"b\" ok', r"token=[redacted] \"b\" ok"),
        (rf"API_KEY={VALUE},token=\"a b\"\nstep \"b\" ok", r"API_KEY=[redacted]\nstep \"b\" ok"),
        (rf"password=\"a b\"{VALUE} \"c d\" ok", r"password=[redacted] \"c d\" ok"),
        (
            rf"--password:\"x,y\",Authorization=\"a\\{VALUE}\",my_token=\"k\" \"b\" ok",
            r"--password:\"[redacted]\" \"b\" ok",
        ),
        (r"--token\": \"}, ok", "--token[redacted] [redacted]"),
        (r"{\"c\": \"--token \\\"\\\"\", \"u\": 1}", r"{\"c\": \"--token [redacted] \"u\": 1}"),
    ],
)
def test_a_second_run_keeps_the_text_after_a_joined_mask(text: str, expected: str) -> None:
    cleaned = redact_text(text)

    expect(cleaned, expected)
    expect(redact_text(cleaned), cleaned)


PRIVATE_KEY = "-----BEGIN PRIVATE KEY-----\na\n-----END PRIVATE KEY-----"


@pytest.mark.parametrize(
    "text",
    [
        rf"password=\"[redacted]\"{VALUE} ok",
        rf"C:\x tokens=[redacted],{VALUE} ok",
        rf"C:\x tokens={PRIVATE_KEY},{VALUE} ok",
        rf"C:\x --password=[redacted]}}{VALUE} ok",
        rf"C:\x authorization: [redacted],{VALUE} ok",
        rf"C:\x https://u:[redacted],{VALUE}@h ok",
    ],
)
def test_a_value_that_goes_on_after_a_mask_is_masked(text: str) -> None:
    cleaned = redact_text(text)

    expect_masked(cleaned)
    expect(cleaned[-3:], " ok")


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        (rf"echo \"token={VALUE}\" done \"b\" ok", r"echo \"token=[redacted] done \"b\" ok"),
        (rf"run \"--token {VALUE}\". Then \"b\" ok", r"run \"--token [redacted] Then \"b\" ok"),
        (
            rf"{{\"log\": \"password={VALUE}\", \"ok\": 1}}",
            r"{\"log\": \"password=[redacted] \"ok\": 1}",
        ),
        (
            rf"{{\"log\": \"password={VALUE}\"}}\nstep 2 failed\nExit code 1",
            r"{\"log\": \"password=[redacted] 2 failed\nExit code 1",
        ),
        (r"{\"e\":\"mail a@b.com\",\"x\":1}", r"{\"e\":\"mail [redacted]\",\"x\":1}"),
        (rf"{{\"h\":\"Bearer {VALUE}\",\"x\":1}}", r"{\"h\":\"Bearer [redacted]\",\"x\":1}"),
    ],
)
def test_a_quote_that_closes_the_text_around_a_value_ends_it(text: str, expected: str) -> None:
    cleaned = redact_text(text)

    expect(cleaned, expected)
    expect(redact_text(cleaned), cleaned)


@pytest.mark.parametrize("name", ["password=", "run --token ", "https://u:"])
def test_a_mask_in_another_case_is_a_mask(name: str) -> None:
    expect(redact_text(rf"C:\x {name}[REDACTED]\nnext"), rf"C:\x {name}[REDACTED]\nnext")


def test_an_open_quote_does_not_close_at_a_word_on_a_later_line() -> None:
    next_lines = "\ninfo\nuser 'bob' ok"

    expect(redact_text(rf"{{\"password\": 'a{VALUE}" + next_lines)[-len(next_lines) :], next_lines)


def test_a_quote_on_the_same_line_closes_the_value_before_a_word() -> None:
    cleaned = redact_text(rf"password=\"a {VALUE}.\"b next \"c\" ok")

    expect(cleaned, r"password=[redacted] next \"c\" ok")


@pytest.mark.parametrize("name", ["_ESCAPED_BREAK", "_ESCAPED_SPACE", "_AFTER_ESCAPED_BREAK"])
def test_both_redactors_read_the_same_escaped_line_break(name: str) -> None:
    expect(getattr(redact_secrets, name), getattr(workarounds, name))


@pytest.mark.parametrize(
    "token",
    [
        "AKIA" + "ABCD1234" * 2,
        "ASIA" + "ABCD1234" * 2,
        "xoxb-" + "1a" * 8,
        "sk-" + "a1" * 12,
        "sk_live_" + "a1" * 8,
        "ghp_" + "a1" * 12,
        "eyJ" + ".".join(["a1" * 5] * 3),
    ],
)
@pytest.mark.parametrize(
    "before",
    [
        r"password=[redacted]\n",
        r"password=\"[redacted]\"\r\n",
        r"password=[redacted]\u000A",
        r"password=[redacted]\u000D",
        r"password=[redacted]\N",
        r"key=-----BEGIN PRIVATE KEY-----\nabc\n-----END PRIVATE KEY-----\u000a",
    ],
)
def test_a_token_on_the_escaped_line_after_a_mask_is_masked(before: str, token: str) -> None:
    masked = redact_text(f"{before}{token} next")

    expect(masked.count(token), 0)
    expect(masked[-len("[redacted] next") :], "[redacted] next")


@pytest.mark.parametrize(
    ("before", "after"),
    [
        (r"curl -H \"", r"\"\necho done"),
        (r"curl -H \'", r"\'\nHTTP/1.1 401 Unauthorized"),
        (r"{\"headers\":[\"", r"\"],\"status\":401}"),
        (r"{\\\"log\\\":\\\"", r"\\\"\\nstep two\\\"}"),
        (r"C:\x \"", r" next"),
        (r"C:\x \"", r"\""),
        (r"C:\x \"", r"\" \"b\" end"),
        (r"sh -c (\"", r"\") end"),
        (r"C:\x \"", r"\"|cat"),
        (r"C:\x '", r"'.\nstep two"),
    ],
)
def test_the_sink_keeps_the_text_after_a_masked_header(before: str, after: str) -> None:
    header = f"{before}Authorization: Bearer "

    expect(redact_secrets.redact_ci_sink(f"{header}{VALUE}{after}").text, f"{header}***{after}")


@pytest.mark.parametrize(
    "value",
    [
        f"Bearer ***${VALUE}",
        rf"Basic CORP\tom:{VALUE}",
        rf"Basic AAAA\"{VALUE}",
        rf"Basic AAAA\"${VALUE}",
        rf"Basic AAAA\"/{VALUE}",
        rf"Basic AAAA\"\{VALUE}",
        rf'Basic AAAA""{VALUE}',
        rf"Basic AAAA\n{VALUE}",
        rf"Basic AAAA\\r\\n{VALUE}",
    ],
)
def test_the_sink_masks_the_rest_of_a_header_after_a_mask(value: str) -> None:
    expect_masked(redact_secrets.redact_ci_sink(rf"C:\x \"Authorization: {value}\" next").text)


@pytest.mark.parametrize("value", [VALUE, f"two {VALUE}", "AKIA" + "ABCD1234" * 2, "***"])
@pytest.mark.parametrize(
    ("before", "quote", "after"),
    [
        (r'{"log":"step\nTOKEN=', r"\"", '","status":"failed"}'),
        (r'{"log":"step\nTOKEN=', "'", '", "status": "failed"}'),
        (r"{\"log\":\"step\\nTOKEN=", r"\\\"", r"\",\"status\":\"failed\"}"),
        (r"{\"log\":\"step\\nTOKEN=", r"\\\"", r"\"\nstep two"),
        (r'{"log":"{\"l\":\"C:\\\\x my_token: ', r"\\\"", r'\"}","status":"failed"}'),
    ],
)
def test_the_sink_keeps_the_fields_after_a_quote_that_closes_two_strings(
    before: str, quote: str, after: str, value: str
) -> None:
    masked = redact_secrets.redact_ci_sink(f"{before}{quote}{value}{quote}{after}").text

    expect(masked, f"{before}{quote}***{quote}{after}")


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        (
            rf"{{\"log\": \"export TOKEN=\\\"{VALUE}\\\"\", \"status\": \"failed\"}}",
            r"{\"log\": \"export TOKEN=[redacted] \"status\": \"failed\"}",
        ),
        (
            rf"{{\"cmd\": \"curl -H \\\"token: {VALUE}\\\"\", \"status\": \"failed\"}}",
            r"{\"cmd\": \"curl -H \\\"token: [redacted] \"status\": \"failed\"}",
        ),
    ],
)
def test_a_quote_that_closes_two_strings_ends_the_value(text: str, expected: str) -> None:
    expect(redact_text(text), expected)


@pytest.mark.parametrize("break_", [r"\n", r"\r\n", r"\\n"])
def test_the_sink_keeps_the_escaped_line_after_a_mask(break_: str) -> None:
    text = rf'{{"log":"step{break_}TOKEN=***{break_}error=E42 code 3"}}'

    expect(redact_secrets.redact_ci_sink(text).text, text)


def test_the_sink_masks_a_value_that_goes_on_after_a_mask() -> None:
    expect_masked(redact_secrets.redact_ci_sink(rf"a\npassword=***{VALUE} next").text)


@pytest.mark.parametrize("token", ["AKIA" + "ABCD1234" * 2, "ghp_" + "a1" * 12, "sk-" + "a1" * 12])
@pytest.mark.parametrize(
    "text",
    [
        r"export API_TOKENS=\"{token}\",\"{secret}\"; next",
        r"my_secret=\"{token}\",{secret}; next",
        r"run --token \"{token}\",\"{secret}\" next",
        r"my_secret=\"{token}\"\n{secret} next",
    ],
)
def test_a_known_token_does_not_uncover_the_value_after_it(text: str, token: str) -> None:
    masked = redact_text(text.format(token=token, secret=VALUE))

    expect_masked(masked)
    expect(masked.count(token), 0)
    expect(masked[-len(" next") :], " next")


@pytest.mark.parametrize("shape", ["bob@example.com", "ghp_" + "a1" * 12])
@pytest.mark.parametrize("depth", [1, 2])
def test_a_shape_at_the_start_of_a_string_keeps_both_quotes(shape: str, depth: int) -> None:
    text = expected = "[redacted] (owner)"
    for _ in range(depth + 1):
        text, expected = (json.dumps({"msg": part, "user": "b"}) for part in (text, expected))

    expect(redact_text(text.replace("[redacted]", shape)), expected)
    expect(redact_text(expected), expected)
