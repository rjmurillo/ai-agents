"""Names such as ``AWS_CREDS`` and bare API keys are masked in the saved push log."""

from __future__ import annotations

import time

import pytest

from tests.require_support import require as verify
from tests.skills.ship.test_ship_push_log import install_redactor

VALUE = "abc123"
OTHER = "hn4tB8sQx6YrE"
CPU_SECONDS = 3
# Key shapes are joined from parts, so that no scanner reads this file as a leak.
LINES = [
    "AWS_CREDS=" + VALUE * 2,
    "SLACK_WEBHOOK_URL=https://hooks.slack" + ".com/services/T0/B0/" + VALUE,
    "sent sk-" + "ant-api03-" + VALUE * 4,
    "sent sk-" + "proj-" + VALUE * 4,
    "sent AI" + "zaSy" + VALUE * 6,
    "AWS_CREDS:\n  " + VALUE * 2,
    "credentials:\n  password: " + VALUE * 2,
    "  credentials:\npassword:\n  " + VALUE * 2,
    "token:\n  AWS_CREDS:\n    " + VALUE * 2,
    "credentials:\n  webhook-url: " + VALUE * 2,
    "  credentials:\nAWS_CREDS:\n  " + VALUE * 2,
    "  credentials:\nAWS_CREDS: \n  " + VALUE * 2,
    "  credentials:\nAWS_CREDS: |\n  " + VALUE * 2,
    "  credentials:\nSLACK_WEBHOOK_URL: Basic\n  " + VALUE * 2,
    "  creds:\n  webhook:\n  " + VALUE * 2,
    f"AWS_CREDS: |\n  webhook:\n  {VALUE}\n  {VALUE * 2}",
    f"AWS_CREDS: |\n  {VALUE}\n  creds:\n  {VALUE * 2}\n  {VALUE}",
    f'credentials: "{VALUE}\nwebhook:\n{VALUE * 2}\n{VALUE}"',
    "AWS_CREDS=\nDB2_CREDS: " + VALUE * 2,
    f"SLACK_WEBHOOK_URL:\nhttps://h/{VALUE * 2}/x?webhook=1",
    f"SLACK_WEBHOOK_URL:\nh.example/{VALUE * 2}/x?a=1&webhook=1",
    f"credentials:\nexample&webhook: {VALUE * 2}",
    f'credentials:\nh.example/x?webhook="a b {VALUE * 2}"',
    f"a/b.yml:1:credentials:\na/b.yml:2:webhook: {VALUE * 2}",
    f"a.yml:1:credentials:\na.yml:2:webhook: {VALUE * 2}",
    f"AWS_CREDS:\nhttps://h/{VALUE * 2}?credential=abcdefgh",
    f"SLACK_WEBHOOK_URL:\nhttps://h/{VALUE * 2}/webhook=1",
    f"SLACK_WEBHOOK_URL:\nhttps://h/{VALUE * 2}/webhook:1",
    f"SLACK_WEBHOOK_URL:\nh.example/{VALUE * 2}/x?webhook=",
    f"SLACK_WEBHOOK_URL:\nh.example/{VALUE * 2}/x?next=/webhook=1",
    f"SLACK_WEBHOOK_URL:\nh.example/{VALUE * 2}/x?my+webhook=1",
    f"credentials:\na/b.env:webhook=({VALUE * 2} {VALUE * 2})",
    f"SLACK_WEBHOOK_URL:\n{VALUE * 2}?webhook=1",
    f"SLACK_WEBHOOK_URL:\n{VALUE * 2}&webhook=1",
    f"credentials:\na/b.env:webhook=\n{VALUE * 2}",
    f'credentials:\na/b.env:webhook=\\"a b {VALUE * 2}\\"',
    f"credentials:\na/b.env:webhook= \n{VALUE * 2}",
    f"credentials:\na/b.yml:webhook:\n{VALUE * 2}",
    f"SLACK_WEBHOOK_URL:\nhttps://h/{VALUE * 2}/webhook=\nok",
    f"credentials:\na/b.env:webhook=|\n  {VALUE * 2}",
    f"credentials:\nh/{VALUE * 2}/x?webhook=  ",
    f"('AWS_CREDS=', '{VALUE * 2}')",
    f"mock('AWS_CREDS:', '{VALUE * 2}')",
    'creds: "a\npassword:"\n  ' + VALUE * 2,
    'password: "ab\ncd":' + VALUE * 2,
]


@pytest.fixture(autouse=True)
def _redactor(fakes):
    install_redactor(fakes)


@pytest.mark.parametrize("line", LINES)
def test_a_broad_name_or_bare_key_is_removed(scripts, tmp_path, line):
    stdout = f"{line}\nFAILED tests/test_x.py::test_token\n"
    path, cause = scripts[3].create_mod.write_push_log(tmp_path, "push", ["exit 1", stdout, ""])
    verify(not cause, cause)
    log = (tmp_path / path).read_text(encoding="utf-8")
    verify(VALUE not in log, log)
    verify("FAILED tests/test_x.py::test_token\n" in log, log)


def test_an_empty_name_in_a_url_at_the_end_of_the_text_is_a_part_of_the_value(scripts, tmp_path):
    text = f"credentials:\nh/{VALUE}/x?webhook="
    path, _ = scripts[3].create_mod.write_push_log(tmp_path, "push", ["exit 1", text, ""])
    verify(VALUE not in (tmp_path / path).read_text(encoding="utf-8"), path)


@pytest.mark.parametrize("end", ["credential", "webhook", "token"])
@pytest.mark.parametrize("tail", ["", ".x", "+ci"])
def test_a_variable_value_before_an_at_sign_is_masked_whole(
    scripts, tmp_path, monkeypatch, end, tail
):
    monkeypatch.setenv("MY_TOKEN", f"{VALUE}/b9{end}")
    text = f"login {VALUE}/b9{end}{tail}@db.example failed"
    path, _ = scripts[3].create_mod.write_push_log(tmp_path, "push", ["exit 1", text, ""])
    log = (tmp_path / path).read_text(encoding="utf-8")
    verify(VALUE not in log, log)
    verify("@db.example failed" in log or tail, log)


def test_a_name_after_a_variable_value_and_an_at_sign_keeps_its_mask(
    scripts, tmp_path, monkeypatch
):
    monkeypatch.setenv("DB_PASSWORD", f"{VALUE}/b9-creds")
    text = f"{VALUE}/b9-creds@DB_PASSWORD={OTHER}"
    path, _ = scripts[3].create_mod.write_push_log(tmp_path, "push", ["exit 1", text, ""])
    log = (tmp_path / path).read_text(encoding="utf-8")
    verify(VALUE not in log and OTHER not in log, log)


def test_a_variable_value_that_ends_in_a_separator_keeps_its_name(scripts, tmp_path, monkeypatch):
    monkeypatch.setenv("DB_PASSWORD", f"q/{VALUE}-creds: ")
    text = f"got q/{VALUE}-creds: {OTHER}\n"
    path, _ = scripts[3].create_mod.write_push_log(tmp_path, "push", ["exit 1", text, ""])
    log = (tmp_path / path).read_text(encoding="utf-8")
    verify("got ***creds: ***\n" in log, log)


def test_a_variable_value_in_a_url_login_keeps_the_host(scripts, tmp_path, monkeypatch):
    monkeypatch.setenv("SHORT_TOKEN", VALUE * 2)
    text = f"fatal: unable to access 'https://user:{VALUE * 2}@git.example.com/org/repo.git/': 403"
    path, _ = scripts[3].create_mod.write_push_log(tmp_path, "push", ["exit 1", text, ""])
    log = (tmp_path / path).read_text(encoding="utf-8")
    verify("'https://git.example.com/org/repo.git/': 403" in log, log)


@pytest.mark.parametrize("end", ["creds", "credential", "webhook_url"])
def test_a_variable_value_that_ends_in_a_broad_name_is_masked_whole(
    scripts, tmp_path, monkeypatch, end
):
    monkeypatch.setenv("A_TOKEN", f"acme/prod/{VALUE}-{end}")
    monkeypatch.setenv("B_TOKEN", "acme/prod")
    text = f"denied: acme/prod/{VALUE}-{end}\nacme/prod/{VALUE}-{end}: {VALUE * 2}\n"
    path, _ = scripts[3].create_mod.write_push_log(tmp_path, "push", ["exit 1", text, ""])
    log = (tmp_path / path).read_text(encoding="utf-8")
    verify(f"denied: ***{end}\n" in log, log)
    verify(VALUE not in log, log)


@pytest.mark.parametrize(
    "value", ["a1@b2/{}-creds", "a1 b2/{}-creds", "a1;{}-credentials", "x/{}webhook_url"]
)
@pytest.mark.parametrize("after", [": {}", "={}", " : {}", "': '{}'", '\\": \\"{}\\"'])
def test_a_variable_value_before_a_separator_leaves_no_secret(
    scripts, tmp_path, monkeypatch, value, after
):
    value = value.format(VALUE)
    monkeypatch.setenv("DB_PASSWORD", value)
    text = f"password: {value}{after.format(OTHER)}\nfailed for {value}{after.format(OTHER)}\n"
    path, _ = scripts[3].create_mod.write_push_log(tmp_path, "push", ["exit 1", text, ""])
    log = (tmp_path / path).read_text(encoding="utf-8")
    verify(VALUE not in log, log)
    verify(OTHER not in log, log)


def test_only_a_name_at_the_end_of_a_variable_value_stays(scripts, tmp_path, monkeypatch):
    monkeypatch.setenv("DB_PASSWORD", f"a1creds@b2/{VALUE}")
    text = f"login failed for a1creds@b2/{VALUE}: bad password"
    path, _ = scripts[3].create_mod.write_push_log(tmp_path, "push", ["exit 1", text, ""])
    log = (tmp_path / path).read_text(encoding="utf-8")
    verify("login failed for ***: bad password" in log, log)


def test_a_mail_login_that_holds_a_variable_value_is_masked_whole(scripts, tmp_path, monkeypatch):
    monkeypatch.setenv("GIT_AUTHOR_NAME", VALUE * 2)
    text = f"Author: Jane <jane.{VALUE * 2}+x@corp.example>"
    path, _ = scripts[3].create_mod.write_push_log(tmp_path, "push", ["exit 1", text, ""])
    verify("Author: Jane <***@corp.example>" in (tmp_path / path).read_text(encoding="utf-8"), path)


def test_a_long_word_is_read_in_linear_time(scripts, tmp_path):
    started = time.process_time()
    scripts[3].create_mod.write_push_log(tmp_path, "push", ["exit 1", "a" * 65536, ""])
    verify(time.process_time() - started < CPU_SECONDS, "too slow")


def test_a_long_indent_before_a_second_name_is_read_in_linear_time(scripts, tmp_path):
    # Clock kept: the cost sits inside one regex search, so no count sees it. Shipped CPU is under
    # 1 s. A pattern that reads the indent before the name check ran past 12 s (2027-01-02).
    size = 2000
    text = "creds:\n  x\n" + " " * size * 4 + "password: " + "a" * size * 4 + "\n"
    started = time.process_time()
    scripts[3].create_mod.write_push_log(tmp_path, "push", ["exit 1", text, ""])
    verify(time.process_time() - started < CPU_SECONDS, "too slow")
