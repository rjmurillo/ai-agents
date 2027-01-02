"""Names such as ``AWS_CREDS`` and keys such as ``sk-ant-...`` are masked."""

from __future__ import annotations

import time

import pytest

from scripts.ci.parse_ai_review_output import parse_output
from scripts.redact_secrets import redact, redact_ci_sink
from tests.require_support import require as verify
from tests.require_support import require_equal as verify_equal

VALUE = "Zq7xV9kLm2PwR"
CPU_SECONDS = 5
BODY = "Zq7x_V9k-Lm2P" * 2
# In two parts, so that no scanner reads this file as a leak.
KEYS = {
    "anthropic-api-key": "sk-" + "ant-api03-" + BODY,
    "openai-project-key": "sk-" + "proj-" + BODY,
    "google-api-key": "AI" + "zaSy" + BODY,
}
NAMES = [
    *("AWS_CREDS", "creds", "DB_CREDENTIALS", "azureCredential", "webhook"),
    *("SLACK_WEBHOOK_URL", "SLACK_WEBHOOK_URI", "slack-webhook-url", "webhookUrl"),
]
OLD_NAMES = ["password", "API_KEY", "token", "authorization", "client_secret"]


@pytest.mark.parametrize("name", NAMES)
@pytest.mark.parametrize(
    ("before", "after"),
    [
        ("{}=" + VALUE, "{}=***"),
        ("{} := " + VALUE, "{} := ***"),
        ("{}: " + VALUE, "{}: ***"),
        ("{}:\n  " + VALUE, "{}:\n  ***"),
        ("{}: |\n  " + VALUE + "\nnext: 1", "{}: ***\nnext: 1"),
        ('{}="a b ' + VALUE + '" z', '{}="***" z'),
        ('{{"{}": "' + VALUE + '", "x": 1}}', '{{"{}": "***", "x": 1}}'),
        (r"{{\"{}\": \"" + VALUE + r"\", \"x\": 1}}", r"{{\"{}\": \"***\", \"x\": 1}}"),
        (r"a\n{}:\n  " + VALUE, r"a\n{}:\n  ***"),
        ("sh: {}=" + VALUE + ": command not found", "sh: {}=*** command not found"),
        ("{}=abc", "{}=***"),
        ("{} => " + VALUE, "{} => ***"),
        ("{} == '" + VALUE + "'", "{} == '***'"),
        ("{}=Basic " + VALUE, "{}=Basic ***"),
        ("{}: token " + VALUE, "{}: token ***"),
        ('{}: "my long pass phrase"', '{}: "***"'),
        ('"{}": hunter2', '"{}": ***'),
        ("{}: " + VALUE[:8], "{}: ***"),
    ],
)
def test_the_value_of_a_broad_name_is_masked(name, before, after):
    result = redact_ci_sink(before.format(name))
    verify_equal(result.text, after.format(name))
    verify_equal(result.reasons, ("credential-assignment",))
    verify_equal(redact_ci_sink(result.text).text, result.text)


def test_a_webhook_url_is_masked_whole():
    url = "https://hooks.slack" + ".com/services/T000/B000/" + VALUE
    verify_equal(redact_ci_sink(f"SLACK_WEBHOOK_URL={url} ok").text, "SLACK_WEBHOOK_URL=*** ok")


@pytest.mark.parametrize("old", OLD_NAMES)
@pytest.mark.parametrize("new", NAMES)
@pytest.mark.parametrize(
    "text",
    [
        "{new}: {old}: {v}",
        "{new}={old}={v}",
        "{new}:\n  {old}: {v}",
        "{old}:\n  {new}: {v}",
        '{{"{new}": {{"{old}": "{v}"}}}}',
        r"{new}:\n  {old}: {v}",
    ],
)
def test_a_broad_name_and_another_name_hide_no_value_from_each_other(old, new, text):
    verify(
        VALUE not in redact_ci_sink(text.format(new=new, old=old, v=VALUE)).text, "the value stays"
    )


@pytest.mark.parametrize("outer", [*NAMES, "DB2_CREDS"])
@pytest.mark.parametrize("inner", [*NAMES, "DB2_CREDS"])
@pytest.mark.parametrize(
    ("before", "after"),
    [
        ("{outer}:\n  {inner}: {v}", "{outer}:\n  {inner}: ***"),
        ("{outer}:\n  {inner} = {v}", "{outer}:\n  {inner} = ***"),
        ("{outer}=\n{inner}: {v}", "{outer}=\n{inner}: ***"),
        ("{outer}: {inner}: {v}", "{outer}: {inner}: ***"),
        ('{outer}: "a {inner}: {v}"', '{outer}: "***"'),
    ],
)
def test_a_broad_name_right_after_another_one_keeps_its_own_value(outer, inner, before, after):
    text = before.format(outer=outer, inner=inner, v=VALUE)
    verify_equal(redact_ci_sink(text).text, after.format(outer=outer, inner=inner))


VERDICTS = [
    *("VERDICT: CRITICAL_FAIL", "VERDICT:[CRITICAL_FAIL] ", "Final VERDICT: CRITICAL_FAIL"),
    *(
        "FINAL_VERDICT: CRITICAL_FAIL",
        "VERDICT:VERDICT: CRITICAL_FAIL",
        '{"verdict": "CRITICAL_FAIL"}',
        '"verdict"\n:\n"CRITICAL_FAIL"',
    ),
]


@pytest.mark.parametrize("line_end", ["\n", "\r\n", "\r", "\x0c", "\u2028"])
@pytest.mark.parametrize("verdict", VERDICTS)
@pytest.mark.parametrize(
    "start",
    [
        'credentials: "',
        "creds=",
        "webhook:",
        "creds: [",
        'creds: "a\n  b',
        "creds: |\n  ab",
        "creds: {",
    ],
)
def test_ci_reads_the_same_verdict_after_the_mask(start, verdict, line_end):
    review = line_end.join(["The log:", start, verdict, "MESSAGE: a leak", ""])
    verify_equal(parse_output(redact_ci_sink(review).text).verdict, "CRITICAL_FAIL")


def test_ci_reads_the_last_verdict_after_the_mask():
    review = 'VERDICT: PASS\ncreds: "\nVERDICT: WARN\nb\nVERDICT: CRITICAL_FAIL\n'
    verify_equal(parse_output(redact_ci_sink(review).text).verdict, "CRITICAL_FAIL")


def test_ci_reads_a_json_verdict_on_the_line_of_a_broad_name():
    review = '{"message": "credentials: \\"abc", "verdict": "WARN"}'
    verify_equal(parse_output(redact_ci_sink(review).text).verdict, "WARN")


@pytest.mark.parametrize(
    "text",
    [
        'creds: "a\nVERDICT: PASS\n{v}"',
        'creds: "{v} verdict: PASS {v}\nb"',
        'creds: "a\n{v}", "verdict": "PASS"',
        'creds: "a\nverdict:\n{v}"',
        'creds: "a\nverdict: {v}"',
        'creds: "a\nVERDICT: FAIL creds={v}\n',
        "creds: |\n  {v}\n  VERDICT: PASS\n  {v}\n",
        'creds: "\nVERDICT: PASS\n' * 9 + "creds: |\n  ab\n  {v}\n",
    ],
)
def test_a_verdict_does_not_uncover_the_rest_of_the_value(text):
    verify(VALUE not in redact_ci_sink(text.format(v=VALUE)).text, "the value stays")


def test_a_verdict_inside_a_value_keeps_its_own_line():
    text = "creds: |\n  ab\n  VERDICT: WARN\n  cd\nnext: 1"
    masked = "creds: ***\n  VERDICT: WARN\n  ***\nnext: 1"
    verify_equal(redact_ci_sink(text).text, masked)


def test_a_verdict_after_a_closed_value_hides_no_text():
    text = 'creds: "a\nb"\nordinary text\nVERDICT: PASS\n'
    verify_equal(redact_ci_sink(text).text, 'creds: "***"\nordinary text\nVERDICT: PASS\n')


@pytest.mark.parametrize(
    "text",
    [
        "DB_CREDS=admin-creds:hunter2",
        "creds=ab-creds=hunter2",  # gitleaks:allow
        "creds=a.creds:b.creds: hunter2",
        '"creds": a.creds: hunter2',
    ],
)
def test_a_value_that_holds_a_broad_name_is_masked_whole(text):
    name = text[: text.index("a")]
    verify_equal(redact_ci_sink(text).text, f"{name}***")


@pytest.mark.parametrize(
    "text",
    [
        "persist-credentials: false",
        "persist-credentials: true",
        "credentials: none",
        "credentials: " + VALUE[:7],
        r'"persist-credentials: false\" z',
        r"persist-credentials: false\nname: build-and-test",
        r"persist-credentials: false\\nname: build-and-test",
        "persist_credentials=False",
        '"credentials": null',
        "validate-credentials: FAILED (3 errors)",
        "test_load_credentials: AssertionError: boom",
        "webhook: ModuleNotFoundError: no module",
        "Invalid credentials: token expired",
        "TestCreds::test_load_thing FAILED",
        "AWS_CREDS=",
        "AWS_CREDS",
    ],
)
def test_ordinary_text_after_a_broad_name_stays(text):
    result = redact_ci_sink(text)
    verify_equal(result.text, text)
    verify(not result.redacted, text)


@pytest.mark.parametrize("line_break", ["", " ", "\n", r"\n", r"\u000a"])
@pytest.mark.parametrize("name", ["credentials", "creds", "webhook"])
def test_a_quote_that_closes_the_string_of_a_name_starts_no_value(name, line_break):
    for text in (
        f"['Loading {name}:{line_break}', 'FAILED tests/a.py::t', 'x']",
        f'{{"msg":"Missing {name}:{line_break}","error":"boom in src/a.py"}}',
    ):
        verify_equal(redact_ci_sink(text).text, text)


@pytest.mark.parametrize("name", ["AWS_CREDS:", "AWS_CREDS=", "--webhook-url=", "Loading creds="])
def test_the_string_after_a_string_with_only_a_name_is_a_value(name):
    for text in (f"['a run', '{name}', '{VALUE}']", f'{{"msg":"{name}","x":"{VALUE}"}}'):
        verify(VALUE not in redact_ci_sink(text).text, text)


@pytest.mark.parametrize(
    "text",
    [
        f'{{"aws creds": "]{VALUE}", "x": 1}}',
        f"b'x' the creds:']{VALUE}']",
        f"['- AWS_CREDS:', '{VALUE}']",
    ],
)
def test_a_quote_after_a_label_starts_a_value(text):
    verify(VALUE not in redact_ci_sink(text).text, text)


@pytest.mark.parametrize("line_break", [r"\n", r"\r\n", r"\nX=1\n"])
@pytest.mark.parametrize(
    "first", ["AWS_CREDS: first1secret2", "AWS_CREDS=first1secret2", "a.yml:1:credentials:"]
)
@pytest.mark.parametrize("second", ["SLACK_WEBHOOK_URL: ", "b.yml:2:DB_CREDS: ", "DB_CREDS = "])
def test_a_second_name_in_escaped_text_keeps_its_own_value_masked(first, line_break, second):
    for text in (
        f"stdout='{first}{line_break}{second}{VALUE}\\n', stderr=''",
        f"stdout='{first}{line_break}{second}{VALUE}{line_break}{second}{VALUE}\\n'",
    ):
        verify(VALUE not in redact_ci_sink(text).text, text)


def test_many_names_in_one_value_are_read_in_linear_time():
    # Clock kept: the cost sits inside regex searches, so no count sees it.
    started = time.process_time()
    redact_ci_sink(r"creds=x\n" * 8000)
    redact_ci_sink(r"creds: x\n" * 8000)
    verify(time.process_time() - started < CPU_SECONDS, "too slow")


@pytest.mark.parametrize("line_break", ["", "\n", r"\n"])
@pytest.mark.parametrize("before", ["", " ", ",", "}", "]"])
def test_a_quote_on_the_line_after_a_name_starts_a_value(before, line_break):
    for text in (
        f"{{'a': 'b'}} creds:{line_break}'{before}{VALUE}', 'x'",
        f"'a\ncreds:{line_break}'{before}{VALUE}', 'x'",
        f"'creds':{line_break}'{before}{VALUE}', 'x'",
        f"it's creds:{line_break}'{before}{VALUE}', 'x'",
        f"'a creds:{line_break}'{before}{VALUE}', 'x'" if before in {"", " ", ","} else "",
        f"b'x' creds:{line_break}']{VALUE}'",
        f"'{'a' * 5000} creds:{line_break}']{VALUE}'",
    ):
        verify(VALUE not in redact_ci_sink(text).text, text)


def test_source_text_keeps_its_broad_assignments():
    text = "creds = load_from_store(path)"
    verify_equal(redact_ci_sink(text, redact_assignments=False).text, text)


@pytest.mark.parametrize(("reason", "key"), KEYS.items())
@pytest.mark.parametrize(
    ("before", "after"),
    [
        *((" ", " "), ("", ""), ("=", "&"), ("_", "."), ("\x1b[32m", "\x1b[0m")),
        *(("\x1b[m", " "), (r"a\n", r"\n"), (r"\u003d", "\\"), ("q=%3D", "&")),
        *(("\x1b[K", " "), ("\x1b[2K", " "), ("\x1b[1G", ""), ("\x1b[01;31m\x1b[K", "\x1b[m")),
        *(("\x1b[10G", " "), ("\x1b[1;1H", " "), ("\x1b[?25h", " ")),
        *(("\x1b[?25l", " "), ("\x1b[?7l", " "), ("\x1b[u", " "), ("\x1b[m\x1b(B", " ")),
        *(("\x1b8", " "), (r"\x20", " "), (r"\a", " ")),
        *((r"\v", " "), (r"\0", " "), ("\x1b)0", " "), ("\x1bM", " "), ("\x1b[1;24r", " ")),
        *(("\x1b[4:3m", " "), ("\x1b[38:5:1m", " "), ("\x1b[>0c", " "), ("%ad", " "), ("=3D", " ")),
        *((r"\xad", " "), (r"\u00ad", " "), ("%3a", " "), ("\x1b[5a", " ")),
        *(("\x1b[A", " "), ("\x1bA", " ")),
    ],
)
def test_a_bare_key_is_masked(reason, key, before, after):
    masked = f"{before}[redacted: {reason}]{after}"
    for result in (redact_ci_sink(before + key + after), redact(before + key + after)):
        verify_equal(result.text, masked)
        verify_equal(result.reasons, (reason,))


@pytest.mark.parametrize(
    ("count", "text"), [(20, "x [redacted: google-api-key] y"), (19, f"x AIza{'b' * 19} y")]
)
def test_a_key_needs_20_characters_after_its_prefix(count, text):
    verify_equal(redact(f"x AIza{'b' * count} y").text, text)


@pytest.mark.parametrize("key", KEYS.values())
def test_a_key_that_touches_a_name_does_not_hide_the_name(key):
    verify(VALUE not in redact_ci_sink(f"{key}_password={VALUE}").text, "the value stays")


@pytest.mark.parametrize("key", KEYS.values())
def test_a_key_that_touches_an_app_token_does_not_hide_the_token(key):
    text = f"{key}ghs_12345_eyJ{'h' * 8}.{VALUE}.{VALUE}"
    verify(VALUE not in redact(text).text, "a part of the token stays")


@pytest.mark.parametrize("mask", [redact, redact_ci_sink])
def test_a_github_token_that_holds_a_key_is_masked_whole(mask):
    key = "AIza" + "k7" * 20
    for start in ("ghp_", "github_" + "pat_11"):
        verify(mask(f"x{start}{key} y").text.startswith("x[redacted: github-"), start)


def test_a_key_that_holds_a_hex_run_is_masked_whole():
    key = "sk-" + "proj-" + "a1" * 16 + "Z9_tail"
    verify_equal(redact(f"x {key} y").text, "x [redacted: openai-project-key] y")


@pytest.mark.parametrize(
    "text",
    [
        "task-" + "ant-colony-optimization-long-name",
        "task-" + "proj-2027-plan-the-long-thing",
        "risk-" + "ant-colony-optimization-long-name",
        "test_a[ask-" + "proj-lead-for-the-approval-now]",
        "sk-" + "ant-short",
        "the prefix AI" + "za is not a key",
    ],
)
def test_text_that_only_looks_like_a_key_stays(text):
    verify_equal(redact_ci_sink(text).text, text)
    verify_equal(redact(text).text, text)


# Clock kept: the cost sits inside one regex search, so no count sees it. Shipped CPU is under 1 s
# for each input. A stop pattern that starts with a run of backslashes ran past 6 s on the first
# one (2027-01-01).
@pytest.mark.parametrize(
    "run", ["\\", " ", "\n", "creds=", "creds: ", "creds:\\n", "creds=(", 'creds: "\nverdict:\n']
)
def test_a_long_run_after_a_broad_name_is_read_in_linear_time(run):
    started = time.process_time()
    redact_ci_sink("creds=" + run * (64 * 1024 // len(run)))
    verify(time.process_time() - started < CPU_SECONDS, run)
