"""Tests for the vernacular gate command (issue #8342)."""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import TYPE_CHECKING

import pytest

from scripts.ci import vernacular_gate as gate
from scripts.ci.vernacular_rules import EXIT_CONFIG, VernacularError, load_banned_words
from scripts.run_with_receipt_child import run_child
from tests.lib.expectations import expect, expect_equal
from tests.skills.review.codeql_repo_fixture import git as _git

if TYPE_CHECKING:
    from collections.abc import Callable

    Change = Callable[[dict[str, str]], None]
    Value = str | dict[str, str] | list[dict[str, str]] | None

REPO_ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture(autouse=True)
def _no_job_summary(monkeypatch: pytest.MonkeyPatch) -> None:
    # In CI, a bypass test would add a false record to the summary of the real job.
    monkeypatch.delenv("GITHUB_STEP_SUMMARY", raising=False)


@pytest.fixture
def repo(tmp_path: Path) -> Path:
    root = tmp_path / "repo"
    root.mkdir()
    _git(root, "init", "-q", "-b", "main")
    (root / "old.md").write_text("A crucial old line.\n\nEnd.\n", encoding="utf-8")
    _git(root, "add", "-A")
    _git(root, "commit", "-q", "-m", "base")
    _git(root, "update-ref", "refs/remotes/origin/main", "HEAD")
    return root


@pytest.fixture
def change(repo: Path) -> Change:
    def commit(files: dict[str, str]) -> None:
        for name, text in files.items():
            (repo / name).parent.mkdir(parents=True, exist_ok=True)
            (repo / name).write_text(text, encoding="utf-8")
        _git(repo, "add", "-A")
        _git(repo, "commit", "-q", "-m", "change")

    return commit


def _run(repo: Path, *args: str) -> int:
    return gate.main(["--repo-root", str(repo), "--base-ref", "origin/main", *args])


def _event(repo: Path, **changes: Value) -> str:
    pull = {
        "base": {"ref": "main"},
        "head": {"sha": _git(repo, "rev-parse", "HEAD")},
        "user": {"login": "someone"},
        "body": "",
        "labels": [],
        **changes,
    }
    path = repo.parent / "event.json"
    path.write_text(json.dumps({"pull_request": pull}), encoding="utf-8")
    return str(path)


def _run_event(repo: Path, *args: str, **changes: Value) -> int:
    return gate.main(["--repo-root", str(repo), "--event", _event(repo, **changes), *args])


def test_a_banned_word_on_a_changed_line_fails(
    repo: Path, change: Change, capsys: pytest.CaptureFixture[str]
) -> None:
    change({"new.md": "Plain.\nA pivotal line.\n"})
    expect_equal(_run(repo), 1)
    out = capsys.readouterr().out
    expect("new.md:2:3: banned_word: 'pivotal'" in out, out)
    expect("suggestion: An important line." in out, out)
    expect("1 finding(s) in 2 changed line(s) of 1 text(s)" in out, out)


def test_an_old_finding_on_an_unchanged_line_passes(repo: Path, change: Change) -> None:
    change({"old.md": "A crucial old line.\n\nA new end.\n"})
    expect_equal(_run(repo), 0)


def test_generated_and_sample_files_are_counted_not_scanned(
    repo: Path, change: Change, capsys: pytest.CaptureFixture[str]
) -> None:
    change(
        {
            "src/codex/skills/x/references/a.md": "A crucial line.\n",
            "tests/fixtures/a.md": "A crucial line.\n",
            "src/claude/skills/x/SKILL.md": "A crucial line.\n",
            "templates/skills/x.SKILL.md.tmpl": "A plain line.\n",
            "code.py": "# A crucial comment.\n",
        }
    )
    expect_equal(_run(repo), 0)
    out = capsys.readouterr().out
    expect("0 finding(s) in 1 changed line(s) of 1 text(s); 3 generated" in out, out)


def test_a_skill_with_no_template_is_scanned(repo: Path, change: Change) -> None:
    change({"src/claude/skills/x/SKILL.md": "A crucial line.\n"})
    expect_equal(_run(repo), 1)


def test_an_open_fence_is_named_with_the_lines_it_hides(
    repo: Path, change: Change, capsys: pytest.CaptureFixture[str]
) -> None:
    change({"new.md": "```\nA crucial line.\n"})
    expect_equal(_run(repo), 0)
    expect("1 changed line(s) after it went unscanned" in capsys.readouterr().out, "no notice")


def test_a_finding_carries_its_line_and_suggestion(repo: Path, change: Change) -> None:
    change({"new.md": "A pivotal line.\n"})
    (found,) = gate.scan_diff(repo, "origin/main", "HEAD", load_banned_words()).findings
    expect_equal(
        (found.path, found.tell.anchor, found.text, found.suggestion),
        ("new.md", 1, "A pivotal line.", "An important line."),
    )


def test_the_pull_request_body_is_scanned(repo: Path, capsys: pytest.CaptureFixture[str]) -> None:
    expect_equal(_run_event(repo, body="Fine.\r\nA robust fix."), 1)
    expect(
        "::error::pull request body line 2: 'robust': " in capsys.readouterr().out, "no annotation"
    )


def test_a_body_with_no_author_or_another_app_is_scanned(repo: Path) -> None:
    expect_equal(_run_event(repo, body="A robust fix.", user=None), 1)
    expect_equal(_run_event(repo, body="A robust fix.", user={"login": "copilot[bot]"}), 1)


def test_a_dependency_bot_body_is_not_scanned(
    repo: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    expect_equal(_run_event(repo, body="A robust fix.", user={"login": "renovate[bot]"}), 0)
    expect("body went unscanned" in capsys.readouterr().out, "the skip is silent")


@pytest.mark.parametrize("label", ["ci:skip-vernacular", "CI:Skip-Vernacular"])
def test_the_label_bypasses_but_still_reports(
    repo: Path, change: Change, capsys: pytest.CaptureFixture[str], label: str
) -> None:
    change({"new.md": "A pivotal line.\n"})
    expect_equal(_run_event(repo, labels=[{"name": label}]), 0)
    text = capsys.readouterr().out
    expect("BYPASSED" in text and "1 finding(s)" in text and "::notice" in text, text)


def test_a_lifted_failure_is_recorded_in_the_job_summary(
    repo: Path, change: Change, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    summary = tmp_path / "summary.md"
    monkeypatch.setenv("GITHUB_STEP_SUMMARY", str(summary))
    label = [{"name": gate.BYPASS_LABEL}]
    _run_event(repo, labels=label)
    expect(not summary.exists(), "a clean pull request has nothing to lift")
    change({"new.md": "A pivotal line.\n"})
    _run_event(repo)
    expect(not summary.exists(), "a failure without the label is not a bypass")
    _run_event(repo, labels=label)
    expect("lifted 1 finding(s)" in summary.read_text(encoding="utf-8"), "no record")


def test_a_lost_bypass_record_is_reported_and_does_not_fail(
    repo: Path,
    change: Change,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    monkeypatch.setenv("GITHUB_STEP_SUMMARY", str(tmp_path))
    change({"new.md": "A pivotal line.\n"})
    expect_equal(_run_event(repo, labels=[{"name": gate.BYPASS_LABEL}]), 0)
    expect("bypass record was not written" in capsys.readouterr().err, "the loss is silent")


def test_another_label_does_not_bypass(repo: Path, change: Change) -> None:
    change({"new.md": "A pivotal line.\n"})
    expect_equal(_run_event(repo, labels=[{"name": "documentation"}]), 1)


def test_the_failure_message_defers_the_label_to_a_maintainer(
    repo: Path, change: Change, capsys: pytest.CaptureFixture[str]
) -> None:
    change({"new.md": "A pivotal line.\n"})
    _run(repo)
    out = capsys.readouterr().out
    expect("a human maintainer can lift it" in out and "do not apply it yourself" in out, out)
    guide = (REPO_ROOT / "CONTRIBUTING.md").read_text(encoding="utf-8")
    section = guide.split("#### Bypassing the Vernacular Gate\n")[1].split("\n#")[0]
    expect(f"A human maintainer MUST add the `{gate.BYPASS_LABEL}` label" in section, section)


def _commands(capsys: pytest.CaptureFixture[str]) -> list[str]:
    rows = capsys.readouterr().out.splitlines()
    return [row for row in rows if row.lstrip().startswith("::") or "##[" in row]


@pytest.mark.parametrize("name", ["x\n::error::forged.md", "::error::forged.md", "##[error]a.md"])
def test_a_file_name_cannot_start_a_workflow_command(
    repo: Path, change: Change, capsys: pytest.CaptureFixture[str], name: str
) -> None:
    change({name: "A pivotal ##[error] line.\n```\nnever closed\n"})
    expect_equal(_run(repo), 1)
    expect_equal(_commands(capsys), [])


def test_a_line_with_only_a_dash_is_reported(repo: Path, change: Change) -> None:
    change({"new.md": "\t\u2013 an item\n\u00a0\u2014 an item\n"})
    expect_equal(_run(repo), 1)


def test_scanned_text_cannot_start_a_workflow_command(
    repo: Path, change: Change, capsys: pytest.CaptureFixture[str]
) -> None:
    change({"a%0A::stop,b.md": "A pivotal ##[error] line.\n"})
    expect_equal(_run_event(repo), 1)
    commands = _commands(capsys)
    expect_equal(len(commands), 1)
    expect("file=a%250A%3A%3Astop%2Cb.md,line=1::" in commands[0], commands[0])


@pytest.mark.parametrize("name", ["vernacular_gate.py", "vernacular_post.py"])
def test_the_scripts_start_with_no_third_party_package(name: str) -> None:
    # CI runs both with a bare `python3`, and the poster runs only after a merge.
    script = REPO_ROOT / "scripts" / "ci" / name
    code, capture, _ = run_child([sys.executable, "-I", "-S", str(script), "--help"], 30)
    expect_equal((code, capture.stream_bytes("err")), (0, b""))


def test_a_missing_base_ref_exits_2(repo: Path, capsys: pytest.CaptureFixture[str]) -> None:
    expect(
        gate.main(["--repo-root", str(repo), "--base-ref", "origin/none"]) == EXIT_CONFIG, "it ran"
    )
    expect("git diff failed" in capsys.readouterr().err, "no error text")


@pytest.mark.parametrize("text", ["{}", "not json", '{"pull_request": {"base": null}}'])
def test_a_bad_event_exits_2(tmp_path: Path, text: str) -> None:
    event = tmp_path / "bad.json"
    event.write_text(text, encoding="utf-8")
    expect_equal(gate.main(["--event", str(event)]), 2)


def test_a_missing_word_list_exits_2(repo: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    def fail() -> set[str]:
        raise VernacularError(EXIT_CONFIG, "no words")

    monkeypatch.setattr(gate, "load_banned_words", fail)
    expect_equal(_run(repo), 2)
