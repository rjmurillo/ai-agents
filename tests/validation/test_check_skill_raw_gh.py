"""Tests for ``scripts/validation/check_skill_raw_gh.py`` and its wiring (issue #7865).

The first test grades the real shipped skills, so CI fails on a new raw ``gh``
instruction even though the pre-PR sequence runs only on a developer machine.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from scripts.validation import check_skill_raw_gh as gate
from scripts.validation import checks_portability, pre_pr_sequence
from scripts.validation.pre_pr import MissingScriptSkip

REPO_ROOT = Path(__file__).resolve().parents[2]


def _write_skill(root: Path, name: str, body: str) -> Path:
    path = root / gate.SKILLS_ROOT / name / "SKILL.md"
    path.parent.mkdir(parents=True)
    path.write_text(body, encoding="utf-8")
    return path


def test_shipped_skills_hold_no_raw_gh_instruction(capsys: pytest.CaptureFixture[str]) -> None:
    code = gate.main(["--repo-root", str(REPO_ROOT)])

    output = capsys.readouterr().out
    assert code == gate.EXIT_OK, output
    # A moved tree prints [SKIP] and exits 0, which must not read as clean.
    assert output.startswith("[PASS]")
    assert " in 0 shipped" not in output


@pytest.mark.parametrize(
    ("body", "command"),
    [
        (
            "base branch (`gh pr view --json baseRefName`, else `main`)",
            "gh pr view --json baseRefName",
        ),
        ("| 1.1 | Fetch PR metadata via `gh pr view` | shown |", "gh pr view"),
        ("Search with ``gh issue list --search x``.", "gh issue list --search x"),
        ("```bash\ngh api repos/o/r/pulls/1\n```", "gh api repos/o/r/pulls/1"),
        ("~~~\nprs=$(gh pr list)\n~~~", "gh pr list)"),
        ("Run `gh --repo o/r pr view 1`.", "gh --repo o/r pr view 1"),
        ("Run `gh -R o/r issue view 1`.", "gh -R o/r issue view 1"),
    ],
)
def test_finds_raw_gh_in_code(body: str, command: str) -> None:
    assert [found[1] for found in gate.raw_gh_commands(body)] == [command]


@pytest.mark.parametrize(
    "body",
    [
        "GitHub skill with gh pr create, gh issue close commands",
        "Run `get_pr_context.py --pull-request 1`.",
        "Run `python3 skills/github/scripts/pr/get_pull_requests.py`.",
        "Sign in with `gh auth login`.",
        "`gh <subcommand>` for operations the harness does not expose.",
        "",
    ],
)
def test_ignores_prose_scripts_and_other_subcommands(body: str) -> None:
    assert gate.raw_gh_commands(body) == []


def test_fence_state_ends_at_the_matching_fence() -> None:
    body = "````md\n```\ngh pr view\n```\n````\nplain gh pr view\n`gh pr list`\n"

    assert [found[:2] for found in gate.raw_gh_commands(body)] == [
        (3, "gh pr view"),
        (7, "gh pr list"),
    ]


@pytest.mark.parametrize("item", ["- ", "* ", "1. ", "2) ", "> - "])
def test_a_fence_on_a_list_line_opens_and_closes(item: str) -> None:
    body = f"{item}```bash\n  gh pr view\n  ```\nplain gh pr list\n"

    assert [found[:2] for found in gate.raw_gh_commands(body)] == [(2, "gh pr view")]


def test_inline_triple_backtick_span_does_not_open_a_fence() -> None:
    body = "```gh pr view``` is raw\nplain gh pr list\n"

    assert [found[0] for found in gate.raw_gh_commands(body)] == [1]


def test_reports_file_and_line(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    _write_skill(tmp_path, "review", "# Review\n\nRun `gh pr view`.\n")

    assert gate.main(["--repo-root", str(tmp_path)]) == gate.EXIT_FINDING
    assert "src/claude/skills/review/SKILL.md:3: `gh pr view`" in capsys.readouterr().out


def test_allowlist_excuses_only_its_own_line_and_skill(tmp_path: Path) -> None:
    allowed = (gate.Allowed("github", "| Raw `gh pr view` |", "forbids it"),)
    _write_skill(tmp_path, "github", "| Raw `gh pr view` | bad |\nRun `gh pr view`.\n")
    _write_skill(tmp_path, "other", "| Raw `gh pr view` | bad |\n")

    count, findings, stale = gate.collect_findings(tmp_path / gate.SKILLS_ROOT, allowed)

    assert count == 2
    assert [(f.skill, f.line) for f in findings] == [("github", 2), ("other", 1)]
    assert stale == []


def test_allowlist_does_not_excuse_a_second_command_on_the_line(tmp_path: Path) -> None:
    allowed = (gate.Allowed("github", "| Raw `gh pr view` |", "forbids it"),)
    _write_skill(tmp_path, "github", "| Raw `gh pr view` | bad | Run `gh pr list` |\n")

    _, findings, stale = gate.collect_findings(tmp_path / gate.SKILLS_ROOT, allowed)

    assert [f.command for f in findings] == ["gh pr list"]
    assert stale == []


def test_stale_allowlist_entry_fails(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    _write_skill(tmp_path, "github", "No commands here.\n")

    assert gate.main(["--repo-root", str(tmp_path)]) == gate.EXIT_FINDING
    assert "stale ALLOWED entry for github" in capsys.readouterr().out


def test_absent_skill_does_not_make_its_entry_stale(tmp_path: Path) -> None:
    _write_skill(tmp_path, "review", "Clean.\n")

    assert gate.main(["--repo-root", str(tmp_path)]) == gate.EXIT_OK


def test_absent_skills_tree_skips(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    assert gate.main(["--repo-root", str(tmp_path)]) == gate.EXIT_OK
    assert "[SKIP]" in capsys.readouterr().out


def test_empty_skills_tree_skips(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    (tmp_path / "src" / "claude" / "skills").mkdir(parents=True)
    assert gate.main(["--repo-root", str(tmp_path)]) == 0
    assert "[SKIP]" in capsys.readouterr().out


def test_missing_repo_root_is_a_config_error(tmp_path: Path) -> None:
    assert gate.main(["--repo-root", str(tmp_path / "absent")]) == gate.EXIT_CONFIG


def test_undecodable_skill_is_a_config_error(tmp_path: Path) -> None:
    _write_skill(tmp_path, "review", "").write_bytes(b"\xff\xfe\x00")

    assert gate.main(["--repo-root", str(tmp_path)]) == gate.EXIT_CONFIG


@pytest.mark.parametrize(
    ("exit_code", "expected"),
    [(gate.EXIT_OK, True), (gate.EXIT_FINDING, False), (gate.EXIT_CONFIG, False)],
)
def test_wrapper_maps_exit_codes(
    monkeypatch: pytest.MonkeyPatch, exit_code: int, expected: bool
) -> None:
    result = (exit_code, "out", "")
    monkeypatch.setattr(checks_portability, "_run_subprocess", lambda *_a, **_k: result)

    assert checks_portability.validate_skill_raw_gh(REPO_ROOT) is expected


def test_wrapper_skips_when_the_script_is_absent(tmp_path: Path) -> None:
    with pytest.raises(MissingScriptSkip):
        checks_portability.validate_skill_raw_gh(tmp_path)


def test_the_pre_pr_sequence_holds_the_gate() -> None:
    names = [entry.name for entry in pre_pr_sequence._SEQUENCE]

    assert "Skill Raw gh Instructions" in names
