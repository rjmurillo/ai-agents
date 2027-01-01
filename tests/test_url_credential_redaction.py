"""The URL rule of ``redact_ci_sink``: a login is masked, and the rule stops at the URL's string.

A URL with no login and no path, such as ``https://host``, can come right before another field. The
rule must not read on over the closing quote to an ``@`` in the value of that field. It would then
hide the name and show the end of the value.
"""

from __future__ import annotations

import json
import time

import pytest

from scripts.redact_secrets import redact_ci_sink
from tests.redaction_test_helpers import OTHER, VALUE, expect, expect_masked

# The punctuation keeps the rule for emails from masking what the URL rule leaves.
SECRET = f"{OTHER}!$@{VALUE}"
HOSTS = ["https://host", "https://host:443", "https://[::1]:80", "https://h?a#b"]
NAMES = ["password", "pwd"]
MAX_SECONDS = 1.0
MASKS = ["******", "***"]
# Parts that fill a long text in the timing test.
UNITS = r"""
    "https://h", "https://h"; "https://h:1/p", https://h:1/, https://h:80,token=
    {"u":"https://h","v":"b"}, "' " \n a a. a- ,a a://b:1/ a://b:1,token=
    https://h:1&token=a@ https://h:1|token=a@ https://h/?token= https://h:1;x= \u000a \u000ax ?a \
""".split()
UNITS.append('{"u":"https://h","v":"p!@q"} ')


def _clean(text: str, *, names_on: bool = True) -> str:
    return redact_ci_sink(text, redact_assignments=names_on).text


def _json(value: object, times: int = 0) -> str:
    text = json.dumps(value, separators=(",", ":"))
    for _ in range(times):
        text = json.dumps(text)
    return text


@pytest.mark.parametrize("names_on", [True, False])
@pytest.mark.parametrize("times", [0, 1, 2])
@pytest.mark.parametrize("name", NAMES)
@pytest.mark.parametrize("url", HOSTS)
def test_the_field_after_a_url_with_no_path_is_masked(
    url: str, name: str, times: int, names_on: bool
) -> None:
    cleaned = _clean(
        _json({"url": url, name: f"{SECRET} {VALUE}", "next": "ok"}, times), names_on=names_on
    )

    expect_masked(cleaned)
    for _ in range(times):
        cleaned = json.loads(cleaned)
    fields = json.loads(cleaned)
    expect(list(fields), ["url", name, "next"])
    expect((fields["url"], fields["next"]), (url, "ok"))
    expect(fields[name] in MASKS, True)


@pytest.mark.parametrize("names_on", [True, False])
@pytest.mark.parametrize("name", NAMES)
@pytest.mark.parametrize(
    "text",
    [
        '["https://host",1,{{"{name}":"{secret}"}}]',
        '[{{"u":"https://host"}},{{"k":"v","{name}":"{secret}"}}]',
        '{{"https://host":{{"{name}":"{secret}"}}}}',
        "{{'url':'https://host','{name}':'{secret}'}}",
        '"https://host",{name}="{secret}"',
        'get("https://host"),{name}="{secret}"',
        '"https://host";{name}:"{secret}"',
        '{{"u":"https://a.com,https://b.com","{name}":"{secret}"}}',
        '{{"u":"jdbc:sqlserver://db:1433;encrypt","{name}":"{secret}"}}',
        '{{"b":"{{\\"u\\":\\"https://host\\"}}","{name}":"{secret}"}}',
        '{{"b":"{{\\"u\\":\\"https://host\\",\\"k\\":\\"v\\"}}","{name}":"{secret}"}}',
        '{{"u":"https://host","k":"C:\\\\","{name}":"{secret}"}}',
    ],
)
def test_the_value_after_the_string_of_a_url_is_masked(
    text: str, name: str, names_on: bool
) -> None:
    cleaned = _clean(text.format(name=name, secret=f"{SECRET} {VALUE}"), names_on=names_on)

    expect(cleaned in [text.format(name=name, secret=mask) for mask in MASKS], True)


@pytest.mark.parametrize("names_on", [True, False])
@pytest.mark.parametrize("separator", [",", ";", "&", "?", "#", "|", r"\n", r"\r\n"])
def test_a_known_name_after_a_url_with_no_quotes_is_masked(separator: str, names_on: bool) -> None:
    """The text can also be one login, so the mask covers the name too."""
    text = f"https://host{separator}password={SECRET}"

    expect(_clean(text, names_on=names_on), "https://******")


@pytest.mark.parametrize("names_on", [True, False])
@pytest.mark.parametrize(
    ("text", "expected"),
    [
        (f"https://user:{VALUE}@host", "https://******@host"),
        (f'"https://user:{VALUE}@host"', '"https://******@host"'),
        (f"https://{VALUE}@host", "https://******@host"),
        (f"https://user:{VALUE}@host/path", "https://******@host/path"),
        (f'https://user:{OTHER}"{VALUE}@host', "https://******@host"),
        (f"'https://{OTHER}'{VALUE}@host'", "'https://******@host'"),
        (f'"https://user:{OTHER}"https://host","k":"{VALUE}@host"', '"https://******@host"'),
        (f"'https://user:{OTHER}'{VALUE}@host'", "'https://******@host'"),
        (f'"https://user:{OTHER}"){VALUE}@host"', '"https://******@host"'),
        (f"https://user:a&password={VALUE}@host/", "https://******@host/"),
        (f"https://user:{OTHER}/{VALUE}@host", "https://******@host"),
        (f"redis://:{OTHER}!{VALUE}@host:6379/0", "redis://******@host:6379/0"),
    ],
)
def test_a_login_is_masked_to_its_end(text: str, expected: str, names_on: bool) -> None:
    result = redact_ci_sink(text, redact_assignments=names_on)

    expect((result.text, result.reasons), (expected, ("url-credential",)))


@pytest.mark.parametrize("names_on", [True, False])
def test_a_second_url_keeps_its_own_mask(names_on: bool) -> None:
    text = f'["https://host","https://user:{OTHER}!{VALUE}@host","https://last"]'

    expect(_clean(text, names_on=names_on), '["https://host","https://******@host","https://last"]')


@pytest.mark.parametrize("names_on", [True, False])
@pytest.mark.parametrize(
    ("text", "expected"),
    [
        (f'["x=https://host",["{SECRET}"]]', '["x=https://host",["******"]]'),
        (f'<a href="https://host">password={SECRET}', '<a href="https://host">******'),
        (f'"http://h:${{PORT}}","{SECRET}"', '"http://h:${PORT}","******"'),
        (f'"https://h:","{SECRET}"', '"https://h:","******"'),
        (f'"https://h:1/?a={OTHER}","{SECRET}"', '"https://h:1/?a=******","******"'),
        (f'"db://h:1;pwd={OTHER}","{SECRET}"', '"db://h:1;pwd=******","******"'),
        (rf"'https://h','{OTHER}\\'\"{VALUE}:@b'", "'https://h','******'"),
        (f'"https://host:443";"{OTHER},{SECRET}"', '"https://host:443";"******"'),
        (f'"https://host","{SECRET}\r{OTHER}"', f'"https://host","******\r{OTHER}"'),
        ('\n=)"https://host"]@', '\n=)"https://host******'),
        (
            _json(["https://host:443", "C:\\", f"{OTHER},{SECRET}"], 1),
            _json(["https://host:443", "C:\\", "******"], 1),
        ),
        (
            f'{{"x":["see https://host"],"pwd":"{SECRET}"}}',
            '{"x":["see https://host"],"pwd":"******"}',
        ),
        (
            f'["x=https://host:443",["{OTHER},\\\\{SECRET}\\\\"]]',
            '["x=https://host:443",["******"]]',
        ),
        (
            _json({"b": _json(["x=https://host"]), "pwd": SECRET}),
            _json({"b": _json(["x=https://host"]), "pwd": "******"}),
        ),
        (
            _json({"b": _json([_json(["x=https://host"])]), "pwd": SECRET}),
            _json({"b": _json([_json(["x=https://host"])]), "pwd": "******"}),
        ),
    ],
)
def test_a_url_in_other_text_ends_with_its_string(text: str, expected: str, names_on: bool) -> None:
    expect(_clean(text, names_on=names_on), expected)


@pytest.mark.parametrize("names_on", [True, False])
def test_a_url_in_other_text_ends_with_its_string_in_indented_json(names_on: bool) -> None:
    value = {"u": "x=https://host", "list": [[SECRET, "ok"]]}
    text = json.dumps(json.dumps(value, indent="\t", separators=(",", ":")))

    masked = json.loads(json.loads(_clean(text, names_on=names_on)))

    expect(masked, {"u": "x=https://host", "list": [["******", "ok"]]})


@pytest.mark.parametrize("names_on", [True, False])
def test_the_options_of_a_second_url_are_masked(names_on: bool) -> None:
    dsn = f"sqlserver://db:1433;password={OTHER}!X9k!{VALUE}@t9"
    cleaned = _clean(_json({"url": "https://host", "dsn": dsn}), names_on=names_on)

    expect_masked(cleaned)
    expect([part for part in ("X9k", "@t9") if part in cleaned], [])


@pytest.mark.parametrize("names_on", [True, False])
@pytest.mark.parametrize(
    ("text", "expected"),
    [
        (f"https://one,password=https://two:80,token={SECRET}", "https://******"),
        (f"https://one,password=https://user:{VALUE}@host/p", "https://******"),
        (f"jdbc:sqlserver://db:1433;user=sa;password={SECRET}", "jdbc:sqlserver://******"),
        (rf"https://host\u000a\u0070assword={SECRET} ok", "https://****** ok"),
        (f'https://host:1";password={SECRET}', "https://******"),
        (f"https://host:443?client_secret={OTHER}/6[L*{VALUE}<@x&b=1", "https://******&b=1"),
        (f"https://host,token=Head:'decoy'={OTHER}!{VALUE}@host", "https://******"),
        (f"https://host?token=Head;{OTHER}:'{VALUE}@tail", "https://******"),
        (f'https://host;password=Head,"{OTHER}",{VALUE}@tail', "https://******"),
        (f'https://host,password=Head="{VALUE}@tail', "https://******"),
        (f"https://user:443;HEADtoken={VALUE}!@host", "https://******"),
        (f'https://host,password="{OTHER}!@b {VALUE}"', 'https://******"'),
        (f'https://"user:{VALUE}"@host', "https://******@host"),
        (f"https://#{VALUE}:a@h https://'u':'{OTHER}'@h", "https://******@h https://******@h"),
    ],
)
def test_no_part_of_a_value_with_no_quotes_is_visible(
    text: str, expected: str, names_on: bool
) -> None:
    expect(_clean(text, names_on=names_on), expected)


@pytest.mark.parametrize("separator", ["&", "?", "#", "|", ")", "(", "-", ""])
def test_a_field_after_a_masked_value_keeps_its_name(separator: str) -> None:
    text = f'https://host?token={OTHER}!@b{separator}password="{VALUE} {OTHER}"'

    cleaned = _clean(text)

    expect_masked(cleaned)
    expect(cleaned.endswith('password="***"'), True)


@pytest.mark.parametrize("names_on", [True, False])
@pytest.mark.parametrize("password", [OTHER, "735913"])
def test_quotes_in_a_json_password_do_not_end_its_url(password: str, names_on: bool) -> None:
    text = _json({"url": f'https://user:{password}","visible","{VALUE}!@host', "keep": "yes"})

    expect(_clean(text, names_on=names_on), '{"url":"https://******@host","keep":"yes"}')


@pytest.mark.parametrize("names_on", [True, False])
@pytest.mark.parametrize("login", ["user:735913", "735913"])
def test_a_password_that_holds_a_name_is_masked_on_both_sides(login: str, names_on: bool) -> None:
    """This text has two readings, a login or a host and a field, so both parts are masked."""
    cleaned = _clean(f"https://{login}&token={OTHER}!{VALUE}@host", names_on=names_on)

    expect_masked(cleaned)
    expect(cleaned.count("7359"), 0)


@pytest.mark.parametrize("names_on", [True, False])
@pytest.mark.parametrize(
    "value",
    [
        f"{OTHER}!https://other/path@/{VALUE}",
        f"https://other/{OTHER}@/{VALUE}",
        f"{OTHER}!a://x@{VALUE}",
    ],
)
def test_a_value_that_holds_a_url_is_masked(value: str, names_on: bool) -> None:
    expect(
        _clean(_json({"url": "https://host", "pwd": value}), names_on=names_on),
        _json({"url": "https://host", "pwd": "******"}),
    )


@pytest.mark.parametrize(
    "text",
    [
        "https://host",
        "",
        "@",
        "https://@host",
        "https:////x@",
        '{"addr":"http://:8080","to":"@scope/package"}',
        "http://:${PORT},to=@scope/package",
        "https://u:\r)@)",
        '{"url":"https://host","note":"no login"}',
        "see https://host:80/a, then https://host/b?c=d#e",
        '{"url":"https://host"} @scope/package',
        '{"url":"https://host","name":"@scope/package"}',
    ],
)
def test_text_with_no_login_stays(text: str) -> None:
    result = redact_ci_sink(text)

    expect((result.text, result.reasons), (text, ()))


@pytest.mark.parametrize("names_on", [True, False])
def test_a_second_run_changes_nothing(names_on: bool) -> None:
    text = f'{{"url":"https://host","pwd":"{SECRET}","to":"redis://:{VALUE}@host"}}'
    cleaned = _clean(text, names_on=names_on)

    expect_masked(cleaned)
    expect(_clean(cleaned, names_on=names_on), cleaned)


@pytest.mark.parametrize("start", ["https://h:", "", '"https://h",', '"https://h:1/'])
@pytest.mark.parametrize("end", ["a!@b", 'n"a!@b"', '","a!@b"'])
@pytest.mark.parametrize("unit", UNITS)
def test_the_time_stays_short_for_many_equal_parts(unit: str, end: str, start: str) -> None:
    text = start + unit * (64_000 // len(unit)) + end
    begin = time.process_time()
    _clean(text, names_on=False)

    expect(time.process_time() - begin < MAX_SECONDS, True)
