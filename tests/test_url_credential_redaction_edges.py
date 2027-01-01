"""The URL rule of ``redact_ci_sink`` at the edges of a value and of a login."""

from __future__ import annotations

import pytest

from scripts.redact_secrets import redact_ci_sink
from tests.redaction_test_helpers import OTHER, SECRET, VALUE, expect, expect_masked, sink_text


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
        (f'"https://host","ok",{SECRET}', '"https://host","ok",******'),
        (f'"https://host:1/","{SECRET}"', '"https://host:1/","******"'),
        (f'{{"url":"https://host"}}-{OTHER},{SECRET}', '{"url":"https://host"}******'),
        (f'"https://host","ok"}}{OTHER}({SECRET}', '"https://host","******'),
    ],
)
def test_a_part_of_a_value_before_its_at_sign_is_masked(
    text: str, expected: str, *, names_on: bool
) -> None:
    cleaned = sink_text(text, names_on=names_on)

    expect_masked(cleaned)
    expect(names_on or cleaned == expected, expected=True)


def test_a_plain_value_that_goes_on_after_its_string_is_masked() -> None:
    cleaned = sink_text(f'"https://host","ci!@b password={OTHER}":"{VALUE}"')

    expect(cleaned, '"https://host","******password=***')


def test_two_values_that_go_on_to_one_line_end_are_masked() -> None:
    """The name between two values must not end the mask of the second one."""
    text = f"'https://one','ci!@b https://two,token=\"{SECRET} {OTHER}"

    expect(sink_text(text), "'https://one','******")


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

    cleaned = sink_text(f'{start}password{quote}:"{SECRET} {VALUE}"')

    expect(cleaned, f'{start}password{quote}:"***"')


@pytest.mark.parametrize("break_", ["\n", "\r\n"])
@pytest.mark.parametrize("names_on", [True, False])
def test_a_header_with_its_token_on_the_next_line_is_masked(break_: str, *, names_on: bool) -> None:
    start = '{"url":"https://host","note":"ci@corp.io\\n'

    for scheme in ("Basic", "token"):
        text = f'{start}Authorization: {scheme}{break_}{OTHER}"}}'
        expect_masked(sink_text(text, names_on=names_on))


@pytest.mark.parametrize(
    "before",
    [
        '"note":"ci@corp.io\\nok"',
        '"path":"ci@C:\\\\x"',
        '"password":"ci@b\\"c"',
        '"pwd":"ci@b\\\\"',
    ],
)
@pytest.mark.parametrize(
    "after",
    [
        f'"headers":["Proxy-Authorization: Basic {OTHER}"]}}',
        f'"Authorization":"Bearer 12|x{OTHER}"}}',
        f'"cmd":"curl -H \'X-Api-Key: token {OTHER}\'"}}',
        f'"n":1}} token=Basic {OTHER}',
    ],
)
def test_a_mask_on_the_only_backslash_keeps_the_scan_for_names(before: str, after: str) -> None:
    """The scan for a name in escaped text starts at a backslash on its line."""
    expect_masked(sink_text(f'{{"url":"https://host",{before},{after}'))


def test_a_name_whose_value_ends_in_the_string_does_not_end_the_mask() -> None:
    text = f'"https://host","ci!@b\\npassword={OTHER} {VALUE}"'

    expect(sink_text(text), '"https://host","******"')


def test_a_name_after_the_string_does_not_move_the_end_of_the_mask() -> None:
    text = f'{{"url":"https://host","note":"ci@b","id":"7","password":"{SECRET}"}}'

    expect(sink_text(text), '{"url":"https://host","note":"******","id":"7","password":"***"}')


@pytest.mark.parametrize("names_on", [True, False])
@pytest.mark.parametrize(
    ("start", "value", "end"),
    [
        ('{"see https://host":"', SECRET, '"}'),
        ('{"msg":"see {https://host:443}","pwd":"', SECRET, '"}'),
        ('{"url":"https://host:","pwd":"', SECRET, '"}'),
        ('{"https://host":1,"pwd":"', SECRET, '"}'),
        ('{"url":"https://host","pwd":"', f'{OTHER}\\",x!@{VALUE}', '"}'),
        ("https://", f"host;password=)@{VALUE}", ""),
    ],
)
def test_only_the_value_with_the_at_sign_is_masked(
    start: str, value: str, end: str, *, names_on: bool
) -> None:
    expect(sink_text(f"{start}{value}{end}", names_on=names_on), f"{start}******{end}")


@pytest.mark.parametrize(
    "after",
    [
        f"ci!@b token='a\\' \",\"{OTHER} {VALUE}'\"",
        f'ci!@b token=\'a\'{OTHER}":"{VALUE}"',
        f'ci!@b\\nAuthorization: Basic\\npassword=\\"{OTHER} {VALUE}\\""',
        f'ok";ci!@password="{OTHER} {VALUE}"',
    ],
)
def test_the_rules_for_names_still_find_a_name_after_the_at_sign(after: str) -> None:
    expect_masked(sink_text(f'"https://host","{after}'))


def test_a_next_field_right_after_the_at_sign_stays_readable() -> None:
    cleaned = sink_text(f"'https://host';{OTHER}@retries:3", names_on=False)

    expect(cleaned, "'https://host';******@retries:3")


def test_a_very_long_quote_masks_up_to_the_line_end() -> None:
    quote = "\\" * 200 + '"'

    cleaned = sink_text(f'"https://host",{quote}{SECRET}{quote},"{VALUE}"\nok', names_on=False)

    expect(cleaned, f'"https://host",{quote}******\nok')


@pytest.mark.parametrize("start", ["Bearer ", "Bearer abcdefgh", "ci.user@Bearer "])
@pytest.mark.parametrize("names_on", [True, False])
def test_shapes_that_overlap_with_no_url_keep_their_reasons(start: str, *, names_on: bool) -> None:
    key = f"-----BEGIN PRIVATE KEY-----\n{VALUE}\n-----END PRIVATE KEY-----"

    result = redact_ci_sink(f"{start}{key} ok", redact_assignments=names_on)

    expect(
        "private-key" in result.reasons and "url-credential" not in result.reasons, expected=True
    )
    expect("ci.user" in result.text, expected=False)


def test_a_private_key_keeps_its_own_reason() -> None:
    key = f"-----BEGIN PRIVATE KEY-----\n{VALUE}\n-----END PRIVATE KEY-----"

    result = redact_ci_sink(f'"https://host","{SECRET}" {key}')

    expect(result.text, '"https://host","******" [redacted: private-key]')
    expect(result.reasons, ("url-credential", "private-key"))


@pytest.mark.parametrize(
    "text",
    [
        f"URL='https://host';PASS='{OTHER}'\"'\"'{SECRET}'",
        f'URL="https://host";PASS="{OTHER}"\'"\'"{SECRET}"',
        f"URL='https://host';PASS='{OTHER}'\\''{SECRET}'",
        f'URL="https://host";PASS="{OTHER}"\'{SECRET}\'',
        f'{{"run":"URL=\\"https://host\\";PASS=\\"{OTHER}\\"\'\\"\'\\"{SECRET}\\""}}',
        f"sh -c \"URL='https://host';PASS='{OTHER}'\"'\"'{SECRET}'\"",
    ],
)
@pytest.mark.parametrize("names_on", [True, False])
def test_a_shell_value_of_joined_strings_is_masked(text: str, *, names_on: bool) -> None:
    expect_masked(sink_text(text, names_on=names_on))


@pytest.mark.parametrize(
    "value",
    [
        f'password:\\n  \\"{OTHER} {VALUE}\\"',
        f'DB_password:\\n[\\"{OTHER}\\", \\"{VALUE}\\"]',
        f'token:\\n{{\\"a\\": \\"{OTHER} {VALUE}\\"}}',
        f'password:\\t\\"{OTHER} {VALUE}\\"',
        f'pin=x\\\\{OTHER}\\npassword:\\n\\"{OTHER} {VALUE}\\"',
    ],
)
def test_a_name_after_an_escaped_line_break_is_still_found(value: str) -> None:
    """The rules for names need the backslash before the name."""
    expect_masked(sink_text(f'{{"url":"https://host","config":"user=ci@corp.io\\n{value}"}}'))


@pytest.mark.parametrize("start", ["\\password='", "token='", "token='ok\\n"])
@pytest.mark.parametrize("line_break", ["\n", "\\n"])
def test_a_mask_stops_at_the_first_name_when_a_later_name_has_a_backslash(
    start: str, line_break: str
) -> None:
    value = f"{start}{OTHER}{line_break}{VALUE}'"

    expect_masked(sink_text(f'"https://host","a@ {value}; password="{OTHER} {VALUE}"'))


@pytest.mark.parametrize("names_on", [True, False])
@pytest.mark.parametrize(
    "start", ['"https://host",x@', "https://host;password=x@", '"https://host","x@']
)
@pytest.mark.parametrize("space", [" ", "\n"])
def test_a_bearer_token_that_a_mask_overlaps_is_masked(
    start: str, space: str, *, names_on: bool
) -> None:
    expect_masked(sink_text(f"{start}Bearer{space}{OTHER}", names_on=names_on))


@pytest.mark.parametrize("after", [")", ">.", "`", ".", "]"])
def test_a_port_before_a_bracket_or_a_period_ends_the_url(after: str) -> None:
    start = f'{{"msg":"see https://host:443{after}","password":"'

    expect(sink_text(f'{start}{SECRET}"}}'), f'{start}***"}}')


def test_a_value_ends_at_its_quote_after_a_name_in_it() -> None:
    text = f'"https://host","{OTHER}!@b https://two,token=\'d!@e","{OTHER}\' z"'

    expect(sink_text(text, names_on=False).startswith('"https://host","******"'), expected=True)


def test_open_strings_on_earlier_lines_do_not_change_a_later_line() -> None:
    lines = f'"https://host","{SECRET}\n' * 90

    cleaned = sink_text(
        f'{lines}{{"url":"https://host","pwd":"{SECRET}","k":"ok"}}', names_on=False
    )

    expect(cleaned.splitlines()[-1], '{"url":"https://host","pwd":"******","k":"ok"}')


def test_many_urls_before_one_long_value_do_not_change_its_end() -> None:
    urls = '"https://host",' * 40

    cleaned = sink_text(f'{urls}"{SECRET}{" x" * 100}","k":"ok"', names_on=False)

    expect(cleaned, f'{urls}"******","k":"ok"')


_KEY_START = "-----BEGIN RSA " + "PRIVATE KEY-----\nMIIabc\n"
_KEY_END = "-----END RSA " + "PRIVATE KEY-----"


@pytest.mark.parametrize("names_on", [True, False])
@pytest.mark.parametrize(
    ("body", "after"),
    [
        (f"(log cut)\ngit clone https://user:{VALUE}@github.com/o/r\ndone", ""),
        (f'{{"url":"https://host","password":"{SECRET}"}}\ndone', ""),
        (f"https://user:{VALUE}@host\n{_KEY_END}", "\ndone"),
    ],
    ids=["cut-key-then-login", "cut-key-then-field", "login-in-closed-key"],
)
def test_a_private_key_that_holds_the_mask_keeps_its_reason(
    body: str, after: str, *, names_on: bool
) -> None:
    result = redact_ci_sink(f"dump\n{_KEY_START}{body}{after}", redact_assignments=names_on)

    expect(result.text, f"dump\n[redacted: private-key]{after}")
    expect(result.reasons, ("url-credential", "private-key"))


@pytest.mark.parametrize(
    "line", [f"https://user:{VALUE}@host", "MIIabc"], ids=["login", "no-login"]
)
def test_a_header_after_a_private_key_on_one_escaped_line_is_masked(line: str) -> None:
    key = f"{_KEY_START}{line}\n{_KEY_END}".replace("\n", "\\n")

    text = f"{key} X-Api-Key: token {OTHER}"
    expect(sink_text(text), "[redacted: private-key] X-Api-Key: ***")
