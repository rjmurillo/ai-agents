"""Tests for the settings that an experiment may change in a run (issue #8209)."""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

from scripts.cradle import __main__ as cli
from scripts.cradle import sandbox
from scripts.cradle.run import Subject, run_scenario
from scripts.cradle.sandbox import CradleError
from scripts.cradle.scenario import Part, Scenario
from scripts.cradle.settings import RANGES, check_settings, parse_settings
from tests.cradle.cradle_helpers import make_record, needs_sandbox, serve_gateway
from tests.eval.oneshot_cases_support import commit, make_repo
from tests.lib.expectations import expect, expect_equal

KNOWN = "issue-7820-non-utf8-skill"
WINDOW = "CLAUDE_CODE_AUTO_COMPACT_WINDOW"
PERCENT = "CLAUDE_AUTOCOMPACT_PCT_OVERRIDE"
OFF = "DISABLE_AUTO_COMPACT"
#: Stands in for Claude Code. Its one file shows which settings it got.
FAKE_CLAUDE = """\
#!/bin/sh
cat >/dev/null
env | grep -i compact | sort >/work/seen.txt
echo '{"type":"result","subtype":"success","is_error":false,"result":"Done."}'
"""


@pytest.mark.parametrize(
    "settings",
    [
        {},
        {WINDOW: "100000"},
        {WINDOW: "1000000"},
        {WINDOW: "120000", PERCENT: "1"},
        {WINDOW: "120000", PERCENT: "100"},
        {OFF: "1"},
        {WINDOW: "120000", PERCENT: "60"},
    ],
)
def test_a_setting_in_its_range_is_allowed(settings: dict[str, str]) -> None:
    check_settings(settings, "an-arm")
    expect_equal(parse_settings([f"{n}={v}" for n, v in settings.items()]), settings)


@pytest.mark.parametrize(
    ("name", "value"),
    [
        (WINDOW, "99999"),
        (WINDOW, "1000001"),
        (WINDOW, "200k"),
        (WINDOW, "0120000"),
        (WINDOW, "120000 "),
        (WINDOW, "-120000"),
        (WINDOW, ""),
        (WINDOW, "\u0661\u0662\u0660\u0660\u0660\u0660"),
        (WINDOW, "9" * 5000),
        (PERCENT, "0"),
        (PERCENT, "101"),
        (OFF, "0"),
        (OFF, "42"),
        (OFF, "true"),
    ],
)
def test_a_value_that_claude_code_would_not_use_is_refused(name: str, value: str) -> None:
    with pytest.raises(CradleError, match="is not allowed"):
        check_settings({name: value}, "an-arm")


@pytest.mark.parametrize(
    "name", ["ANTHROPIC_BASE_URL", "ANTHROPIC_AUTH_TOKEN", "PATH", "", WINDOW.lower()]
)
def test_no_other_value_reaches_the_worker(name: str) -> None:
    with pytest.raises(CradleError, match="is no setting of a run") as caught:
        check_settings({name: "120000"}, "an-arm")
    expect(all(allowed in str(caught.value) for allowed in RANGES), "the error lacks the names")


@pytest.mark.parametrize(
    ("settings", "arm", "problem"),
    [
        ({OFF: "1", WINDOW: "120000"}, "an-arm", "without effect"),
        ({OFF: "1", PERCENT: "60"}, "an-arm", "without effect"),
        ({PERCENT: "60"}, "an-arm", "needs CLAUDE_CODE_AUTO_COMPACT_WINDOW beside it"),
        ({WINDOW: "120000"}, "baseline", "is not the baseline"),
    ],
)
def test_a_set_that_misleads_is_refused(settings: dict[str, str], arm: str, problem: str) -> None:
    with pytest.raises(CradleError, match=problem):
        check_settings(settings, arm)


@pytest.mark.parametrize(
    ("texts", "problem"),
    [([WINDOW], "has no '='"), ([f"{WINDOW}=120000", f"{WINDOW}=130000"], "is given twice")],
)
def test_a_text_that_is_no_setting_is_refused(texts: list[str], problem: str) -> None:
    with pytest.raises(CradleError, match=problem):
        parse_settings(texts)


def test_the_command_hands_the_settings_to_the_run(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    seen: list[Subject] = []

    def fake(_: Scenario, subject: Subject, *_rest: Path) -> dict[str, str]:
        seen.append(subject)
        return make_record()

    monkeypatch.setattr(cli, "run_scenario", fake)
    argv = ["run", KNOWN, "--arm", "small", "--out", str(tmp_path / "one.json")]
    code = cli.main([*argv, "--setting", f"{WINDOW}=120000", "--setting", f"{PERCENT}=60"])
    expect_equal(code, 0)
    expect_equal([subject.settings for subject in seen], [{WINDOW: "120000", PERCENT: "60"}])


@pytest.mark.parametrize(
    ("text", "problem"),
    [
        ("ANTHROPIC_BASE_URL=http://127.0.0.1:1", "is no setting of a run"),
        (f"{WINDOW}=5", "is not allowed"),
        (WINDOW, "has no '='"),
    ],
)
def test_a_refused_setting_costs_nothing(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str], text: str, problem: str
) -> None:
    monkeypatch.setattr(sandbox, "find_tool", lambda _: pytest.fail("the run started"))
    expect_equal(cli.main(["run", KNOWN, "--arm", "small", "--setting", text]), 2)
    expect(problem in capsys.readouterr().err, "the error does not name the problem")


@needs_sandbox
@pytest.mark.parametrize("settings", [{}, {WINDOW: "120000", PERCENT: "60"}])
def test_the_worker_gets_exactly_the_settings(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, settings: dict[str, str]
) -> None:
    fake = tmp_path / "claude"
    fake.write_text(FAKE_CLAUDE, encoding="utf-8")
    fake.chmod(0o755)
    repo = make_repo(tmp_path)
    base = commit(repo, {"keep.py": "KEEP = 1\n"}, "base")
    issue = ("one", "owner/name", 7, "Title", "Body")
    scenario = Scenario(*issue, base, (Part(7, base, ("t.py",), ("t::a",)),))
    monkeypatch.setattr(sandbox, "find_tool", lambda _: str(fake))
    monkeypatch.setenv("ANTHROPIC_AUTH_TOKEN", "a-real-token")
    monkeypatch.setenv(OFF, "1")
    with serve_gateway() as gateway:
        monkeypatch.setenv("ANTHROPIC_BASE_URL", f"http://127.0.0.1:{gateway.port}")
        subject = Subject("claude-x", "high", "an-arm", settings=settings)
        record = run_scenario(scenario, subject, Path(sys.prefix), repo)
    added = [
        line[1:]
        for line in record["result"]["diff"].splitlines()
        if line.startswith("+") and not line.startswith("+++")
    ]
    expect_equal(added, sorted(f"{name}={value}" for name, value in settings.items()))
    expect_equal(record["subject"]["settings"], settings)
