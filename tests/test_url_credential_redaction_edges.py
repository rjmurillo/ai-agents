"""The URL rule of ``redact_ci_sink`` at the edges of a value and of a login."""

from __future__ import annotations

import pytest

from scripts.redact_secrets import redact_ci_sink
from tests.redaction_test_helpers import OTHER, VALUE, expect, expect_masked

SECRET = f"{OTHER}!$@{VALUE}"


def _clean(text: str, *, names_on: bool = True) -> str:
    return redact_ci_sink(text, redact_assignments=names_on).text


@pytest.mark.parametrize("names_on", [True, False])
@pytest.mark.parametrize(
    ("text", "expected"),
    [
        (f'"https://host","{OTHER}"";@{VALUE}"', '"https://host","******"'),
        (f'"https://host","{OTHER}"",{SECRET}"', '"https://host","******"'),
        (f"('https://host','{OTHER}'',{SECRET}','ok')", "('https://host','******','ok')"),
        (f"U='https://host';D='{SECRET};password=it'\\''{OTHER}'", "U='https://host';D='******'"),
        (f'"https://host","{OTHER}\\\\"",{SECRET}"', '"https://host","******"'),
        (f'"https://host","{SECRET} password=\'{OTHER} {VALUE}\'"', '"https://host","******"'),
        (f'"https://host:1/","{SECRET}"', '"https://host:1/","******"'),
        (f'{{"url":"https://host"}}-{OTHER},{SECRET}', '{"url":"https://host"}******'),
        (f'"https://host","ok"}}{OTHER}({SECRET}', '"https://host","ok"}******'),
    ],
)
def test_a_part_of_a_value_before_its_at_sign_is_masked(
    text: str, expected: str, names_on: bool
) -> None:
    cleaned = _clean(text, names_on=names_on)

    expect_masked(cleaned)
    expect(names_on or cleaned == expected, True)


def test_a_plain_value_that_goes_on_after_its_string_is_masked() -> None:
    cleaned = _clean(f'"https://host","ci!@b password={OTHER}":"{VALUE}"')

    expect(cleaned, '"https://host","******password=***')


def test_two_values_that_go_on_to_one_line_end_are_masked() -> None:
    """The name between two values must not end the mask of the second one."""
    text = f"'https://one','ci!@b https://two,token=\"{SECRET} {OTHER}"

    expect(_clean(text), "'https://one','******")


@pytest.mark.parametrize(
    "start",
    [
        '{"url":"http://:$PORT","',
        '{"url":"http://:{port}","',
        '{"url":"tcp://:http","',
        '{"url":"http://:8080-8090","',
        '[http://:8080],"',
        "(http://:8080),",
        "http://:$PORT,",
        "http://:8080&",
        '{"url":"x_https://host:x","',
        '{"url":"9https://host:x","',
        '{"url":"\u5730https://host:x","',
    ],
)
def test_an_address_that_is_not_a_login_keeps_the_next_name(start: str) -> None:
    quote = start[-1].strip(",&")

    cleaned = _clean(f'{start}password{quote}:"{SECRET} {VALUE}"')

    expect(cleaned, f'{start}password{quote}:"***"')


def test_a_private_key_keeps_its_own_reason() -> None:
    key = f"-----BEGIN PRIVATE KEY-----\n{VALUE}\n-----END PRIVATE KEY-----"

    result = redact_ci_sink(f'"https://host","{SECRET}" {key}')

    expect(result.text, '"https://host","******" [redacted: private-key]')
    expect(result.reasons, ("url-credential", "private-key"))
