"""Every SKILL.md in every shipped skill tree passes the frontmatter gate.

CI runs the pytest legs on every PR, so this holds GP-003 (name, description,
top-level SemVer version, license) on the real corpus even when nobody runs
``pre_pr.py``. The temporary-tree tests prove the entry point can fail.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from scripts.validation.skill_frontmatter import validate_skill_frontmatter

REPO_ROOT = Path(__file__).resolve().parents[1]
_GOOD = b"---\nname: alpha\ndescription: d\nversion: 1.0.0\nlicense: MIT\n---\n"


def _skill(root: Path, prefix: str, body: bytes) -> None:
    target = root / prefix / "alpha" / "SKILL.md"
    target.parent.mkdir(parents=True)
    target.write_bytes(body)


def test_real_corpus_passes(capsys: pytest.CaptureFixture[str]) -> None:
    ok = validate_skill_frontmatter(REPO_ROOT)

    assert ok, capsys.readouterr().out


def test_a_good_tree_passes(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    _skill(tmp_path, ".claude/skills", _GOOD)

    assert validate_skill_frontmatter(tmp_path) is True
    assert "1 of 1 SKILL.md passed" in capsys.readouterr().out


@pytest.mark.parametrize(
    ("claude_body", "encoding_error", "passed_count"),
    [
        pytest.param(_GOOD, None, 2, id="schema-only"),
        pytest.param(_GOOD + b"\xff", "File is not valid UTF-8", 1, id="non-utf8"),
    ],
)
def test_scan_reports_invalid_skills_across_trees(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    claude_body: bytes,
    encoding_error: str | None,
    passed_count: int,
) -> None:
    _skill(tmp_path, ".claude/skills", claude_body)
    _skill(tmp_path, "src/copilot-cli/skills", _GOOD)
    _skill(tmp_path, "src/hermes/pack/skills", _GOOD.replace(b"version: 1.0.0\n", b""))

    assert validate_skill_frontmatter(tmp_path) is False
    out = capsys.readouterr().out
    assert (
        "[FAIL] src/hermes/pack/skills/alpha/SKILL.md\n  - Missing required field: version" in out
    )
    if encoding_error is not None:
        assert f"[FAIL] .claude/skills/alpha/SKILL.md\n  - {encoding_error}" in out
    assert f"{passed_count} of 3 SKILL.md passed" in out


def test_no_skill_files_fails(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    assert validate_skill_frontmatter(tmp_path) is False
    assert "No SKILL.md found" in capsys.readouterr().out
