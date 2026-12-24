"""Tests for the vernacular gate command (issue #8342)."""

from __future__ import annotations

import json
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest

from scripts.ci import vernacular_gate as gate
from tests.lib.expectations import expect, expect_equal
from tests.skills.review.codeql_repo_fixture import git as _git

REPO_ROOT = Path(__file__).resolve().parents[2]
Change = Callable[[dict[str, str]], None]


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


def _event(repo: Path, **changes: Any) -> str:
    pull = {
        "base": {"ref": "main"},
        "head": {"sha": _git(repo, "rev-parse", "HEAD")},
        "user": {"type": "User"},
        "body": "",
        "labels": [],
        **changes,
    }
    path = repo.parent / "event.json"
    path.write_text(json.dumps({"pull_request": pull}), encoding="utf-8")
    return str(path)


def _run_event(repo: Path, *args: str, **changes: Any) -> int:
    return gate.main(["--repo-root", str(repo), "--event", _event(repo, **changes), *args])


def _saved(directory: Path) -> list[dict[str, Any]]:
    findings: list[dict[str, Any]] = json.loads((directory / gate.FINDINGS_FILE).read_text())[
        "findings"
    ]
    return findings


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


def test_findings_are_written_for_the_poster(repo: Path, change: Change, tmp_path: Path) -> None:
    change({"new.md": "A pivotal line.\n"})
    expect_equal(_run(repo, "--output-dir", str(tmp_path / "out")), 1)
    (found,) = _saved(tmp_path / "out")
    expect_equal(
        (found["path"], found["anchor"], found["text"], found["suggestion"]),
        ("new.md", 1, "A pivotal line.", "An important line."),
    )


def test_the_pull_request_body_is_scanned_but_not_posted(
    repo: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    out = str(tmp_path / "out")
    expect_equal(_run_event(repo, "--output-dir", out, body="Fine.\r\nA robust fix."), 1)
    expect_equal(_saved(tmp_path / "out"), [])
    expect("::error::pull request body line 2%3A" in capsys.readouterr().out, "no annotation")


def test_a_bot_body_is_not_scanned(repo: Path) -> None:
    expect_equal(_run_event(repo, body="A robust fix.", user={"type": "Bot"}), 0)


@pytest.mark.parametrize("label", ["ci:skip-vernacular", "CI:Skip-Vernacular"])
def test_the_label_bypasses_but_still_reports(
    repo: Path, change: Change, tmp_path: Path, capsys: pytest.CaptureFixture[str], label: str
) -> None:
    change({"new.md": "A pivotal line.\n"})
    out = tmp_path / "out"
    expect_equal(_run_event(repo, "--output-dir", str(out), labels=[{"name": label}]), 0)
    text = capsys.readouterr().out
    expect("BYPASSED" in text and "1 finding(s)" in text and "::notice" in text, text)
    expect_equal(_saved(out), [])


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


def test_scanned_text_cannot_start_a_workflow_command(
    repo: Path, change: Change, capsys: pytest.CaptureFixture[str]
) -> None:
    change({"a%0A::stop,b.md": "A pivotal line.\n"})
    expect_equal(_run_event(repo), 1)
    commands = [row for row in capsys.readouterr().out.splitlines() if row.startswith("::")]
    expect_equal(len(commands), 1)
    expect("file=a%250A%3A%3Astop%2Cb.md,line=1::" in commands[0], commands[0])


def test_a_missing_base_ref_exits_2(repo: Path, capsys: pytest.CaptureFixture[str]) -> None:
    expect_equal(gate.main(["--repo-root", str(repo), "--base-ref", "origin/none"]), 2)
    expect("git diff failed" in capsys.readouterr().err, "no error text")


@pytest.mark.parametrize("text", ["{}", "not json", '{"pull_request": {"base": null}}'])
def test_a_bad_event_exits_2(repo: Path, tmp_path: Path, text: str) -> None:
    event = tmp_path / "bad.json"
    event.write_text(text, encoding="utf-8")
    expect_equal(gate.main(["--repo-root", str(repo), "--event", str(event)]), 2)


def test_a_missing_word_list_exits_2(repo: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    def fail() -> set[str]:
        raise ValueError("no words")

    monkeypatch.setattr(gate, "load_banned_words", fail)
    expect_equal(_run(repo), 2)
