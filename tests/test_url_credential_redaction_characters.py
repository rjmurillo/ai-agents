"""The URL rule of ``redact_ci_sink``: each character that can end a URL, a string, or a value.

Each case fails if the rule loses one character from its list, and a part of a value then shows.
"""

from __future__ import annotations

import pytest

from scripts.redact_secrets import redact_ci_sink
from tests.redaction_test_helpers import OTHER, VALUE, expect

SECRET = f"{OTHER}!$@{VALUE}"
MASKS = ["******", "***"]


def _clean(text: str, *, names_on: bool = True) -> str:
    return redact_ci_sink(text, redact_assignments=names_on).text


@pytest.mark.parametrize("names_on", [True, False])
@pytest.mark.parametrize(
    ("before", "after"),
    [
        ('[{"m":"see https://host"},{"pwd":"', '"}]'),
        ('{"a":("see https://host"),"pwd":("', '")}'),
        ('f("see https://host"),("', '")'),
        ('{"b":"{\\"u\\":\\"see https://host\\"}","pwd":"', '"}'),
        ('{"b":"f(\\"see https://host\\")","pwd":"', '"}'),
        ('{"b":"[[\\"see https://host\\"]]","pwd":"', '"}'),
        ('[["see https://host"]],"', '"'),
        ('"see https://host",[["', '"]]'),
        ('"https://host#","', '"'),
        ('"https://host&","', '"'),
        ('"https://host|","', '"'),
        ("'https://host#','", "'"),
        ("'https://host&','", "'"),
        ('\\"https://host#\\",\\"', '\\"'),
        ('\\"https://host&\\",\\"', '\\"'),
        ('"x=\'https://host\'","', '"'),
        ("('see https://host','", "')"),
        ('"https://[AB::1]","', '"'),
        ('"https://[ab::1]","', '"'),
        ('"https://[::ffff:1.2.3.4]","', '"'),
    ],
)
def test_only_the_value_after_the_string_of_a_url_is_masked(
    before: str, after: str, names_on: bool
) -> None:
    cleaned = _clean(f"{before}{SECRET}{after}", names_on=names_on)

    expect(cleaned in [f"{before}{mask}{after}" for mask in MASKS], True)


@pytest.mark.parametrize("names_on", [True, False])
@pytest.mark.parametrize("separator", ["#", "&", ";", "|"])
def test_text_after_the_host_is_masked_with_the_next_value(separator: str, names_on: bool) -> None:
    text = f'"https://host{separator}{OTHER}","{SECRET}"'

    expect(_clean(text, names_on=names_on), f'"https://host{separator}******","******"')


@pytest.mark.parametrize("names_on", [True, False])
@pytest.mark.parametrize("end", [",", ";", "?", "#", "|", ")", "}", "]", '"', "'", "\\"])
def test_a_value_with_no_quotes_is_masked_to_its_end(end: str, names_on: bool) -> None:
    text = f"https://host;password=z!@{OTHER}{end}ok"

    expect(_clean(text, names_on=names_on), f"https://******{end}ok")


@pytest.mark.parametrize("names_on", [True, False])
@pytest.mark.parametrize(
    ("text", "expected"),
    [
        (f"h2c://u):{SECRET}", f"h2c://******@{VALUE}"),
        (f"git+ssh://u):{SECRET}", f"git+ssh://******@{VALUE}"),
        (f"x.y://u):{SECRET}", f"x.y://******@{VALUE}"),
        (f"svn-x://u):{SECRET}", f"svn-x://******@{VALUE}"),
        (f"https://host,token:{SECRET}", "https://******"),
        (f'"https://host",{{"{OTHER}\',\'{SECRET}"', '"https://host",{"******"'),
    ],
)
def test_a_login_or_a_loose_value_is_masked(text: str, expected: str, names_on: bool) -> None:
    """The text after the ``@`` of a login is the host, so it stays."""
    expect(_clean(text, names_on=names_on), expected)


@pytest.mark.parametrize("start", [",", ";", "}", "]"])
def test_a_named_value_can_start_with_a_character_that_ends_one(start: str) -> None:
    text = f'"https://host","ci!@b token={start}{OTHER}":'

    expect(_clean(text), '"https://host","******":')


@pytest.mark.parametrize(("quote", "inside"), [('"', '"'), ("'", "'"), ('\\"', "\\")])
def test_a_named_value_goes_on_after_a_quote_or_a_backslash_inside_it(
    quote: str, inside: str
) -> None:
    text = f"{quote}https://host{quote},{quote}ci!@b password:={OTHER}{inside}]{VALUE}{quote}"

    expect(_clean(text), f"{quote}https://host{quote},{quote}******{quote}")


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        (
            f'"https://host","ci!@b password=({OTHER} {VALUE}","{VALUE}"',
            '"https://host","******password=***',
        ),
        (
            f'"https://host","ci!@b password={{{OTHER} {VALUE}","{VALUE}"',
            '"https://host","******password=***',
        ),
        (f'"https://host","ci!@b token=a {OTHER}":"ok"', '"https://host","******":"ok"'),
        (
            f'"https://host","ci!@b Authorization: Bearer  "{OTHER}":"{SECRET}"',
            '"https://host","******Authorization: ***',
        ),
        (f'"https://host","ci!@b password="{OTHER}"}}{VALUE}"', '"https://host","******"'),
        (f'"https://host","ci!@b password="{OTHER}"]{VALUE}"', '"https://host","******"'),
        (f'"https://host","ci!@b token=\'a\', {OTHER}","ok"', '"https://host","******","ok"'),
        (f'"https://host","ci!@b token=\'a\'; {OTHER}","ok"', '"https://host","******","ok"'),
    ],
)
def test_a_named_value_inside_the_value_with_the_at_sign_is_masked(
    text: str, expected: str
) -> None:
    expect(_clean(text), expected)


@pytest.mark.parametrize(("start", "end"), ["[]", "{}", "()"])
def test_a_named_value_goes_on_after_its_closing_bracket(start: str, end: str) -> None:
    text = f'"https://host","ci!@b token={start}{OTHER}{end}{VALUE}'

    expect(_clean(text), '"https://host","******')
