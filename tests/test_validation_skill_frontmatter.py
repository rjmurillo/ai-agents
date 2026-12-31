"""Tests for scripts.validation.skill_frontmatter module.

Validates YAML frontmatter for SKILL.md files per ADR-040.
Covers YAML syntax, required fields, name/description/model/tools validation,
argument-hint scalar validation,
CI vs local mode behavior, and edge cases.
"""

from __future__ import annotations

from pathlib import Path
from unittest.mock import patch

import pytest

from scripts.validation import skill_frontmatter as _sf_mod
from scripts.validation.skill_frontmatter import (
    build_parser,
    get_skill_files,
    main,
    parse_frontmatter,
    validate_allowed_tools,
    validate_description,
    validate_model,
    validate_name,
    validate_skill_file,
)
from tests.lib.expectations import expect_equal

# ---------------------------------------------------------------------------
# parse_frontmatter
# ---------------------------------------------------------------------------


class TestParseFrontmatter:
    """Tests for YAML frontmatter parsing."""

    def test_valid_frontmatter(self) -> None:
        content = "---\nname: test-skill\ndescription: A test skill\n---\nBody"
        result = parse_frontmatter(content)
        assert result.is_valid is True
        assert result.frontmatter["name"] == "test-skill"
        assert result.frontmatter["description"] == "A test skill"
        assert not result.errors

    def test_missing_start_delimiter(self) -> None:
        content = "name: test-skill\ndescription: A test skill\n---"
        result = parse_frontmatter(content)
        assert result.is_valid is False
        assert any("start with '---'" in e for e in result.errors)

    def test_missing_end_delimiter(self) -> None:
        content = "---\nname: test-skill\ndescription: A test skill"
        result = parse_frontmatter(content)
        assert result.is_valid is False
        assert any("end with '---'" in e for e in result.errors)

    def test_tab_characters_rejected(self) -> None:
        content = "---\nname:\ttest-skill\ndescription: A test skill\n---"
        result = parse_frontmatter(content)
        assert result.is_valid is False
        assert any("spaces for indentation" in e for e in result.errors)

    def test_multiline_description_with_folded_style(self) -> None:
        content = "---\nname: test-skill\ndescription: >\n  This is a multiline\n  description\n---"
        result = parse_frontmatter(content)
        assert result.is_valid is True
        assert "multiline" in result.frontmatter["description"]

    def test_array_values_parsed(self) -> None:
        content = (
            "---\nname: test-skill\ndescription: Test\nallowed-tools:\n  - bash\n  - edit\n---"
        )
        result = parse_frontmatter(content)
        assert result.is_valid is True
        assert "bash" in result.frontmatter["allowed-tools"]
        assert "edit" in result.frontmatter["allowed-tools"]

    def test_empty_frontmatter_between_delimiters(self) -> None:
        content = "---\n---\nBody"
        result = parse_frontmatter(content)
        assert result.is_valid is True
        assert result.frontmatter == {}

    def test_literal_block_scalar(self) -> None:
        content = "---\nname: test-skill\ndescription: |\n  Line one\n  Line two\n---"
        result = parse_frontmatter(content)
        assert result.is_valid is True
        assert "Line one" in result.frontmatter["description"]


# ---------------------------------------------------------------------------
# validate_name
# ---------------------------------------------------------------------------


class TestTabOnlyFirstLine:
    def test_tab_only_first_payload_line_is_reported(self) -> None:
        """The opening fence must not absorb a tab-only line before the checks."""
        result = parse_frontmatter("---\n\t\nname: demo\ndescription: Example use case.\n---\n")
        assert any("tabs not allowed" in error for error in result.errors)
        assert any("YAML parse error" in error for error in result.errors)


class TestValidateName:
    """Tests for name field validation."""

    def test_valid_lowercase_with_hyphens(self) -> None:
        assert validate_name("my-test-skill-123") == []

    def test_valid_numeric_only(self) -> None:
        assert validate_name("12345") == []

    def test_hyphens_at_boundaries_rejected(self) -> None:
        # agentskills.io: name must not start or end with a hyphen.
        assert any("starts or ends with a hyphen" in e for e in validate_name("-test-skill-"))

    def test_consecutive_hyphens_rejected(self) -> None:
        assert any("consecutive hyphens" in e for e in validate_name("test--skill"))

    def test_name_must_match_directory(self) -> None:
        assert validate_name("test-skill", "test-skill") == []
        assert any("must match its directory" in e for e in validate_name("test-skill", "other"))

    def test_non_string_name_rejected(self) -> None:
        assert validate_name(123) == ["name must be a string, got int"]

    def test_valid_max_length_64(self) -> None:
        assert validate_name("a" * 64) == []

    def test_missing_name(self) -> None:
        errors = validate_name(None)
        assert any("Missing required field" in e for e in errors)

    def test_empty_name(self) -> None:
        errors = validate_name("")
        assert any("Missing required field" in e for e in errors)

    def test_whitespace_only_name(self) -> None:
        errors = validate_name("   ")
        assert any("Missing required field" in e for e in errors)

    def test_uppercase_letters_rejected(self) -> None:
        errors = validate_name("My-Test-Skill")
        assert any("Invalid name format" in e for e in errors)
        assert any("uppercase" in e for e in errors)

    def test_special_characters_rejected(self) -> None:
        errors = validate_name("test_skill!")
        assert any("Invalid name format" in e for e in errors)
        assert any("characters other than a-z, 0-9, and hyphen" in e for e in errors)

    def test_exceeds_64_characters(self) -> None:
        errors = validate_name("a" * 65)
        assert any("exceeds 64 characters" in e for e in errors)
        assert any("found 65" in e for e in errors)


# ---------------------------------------------------------------------------
# validate_description
# ---------------------------------------------------------------------------


class TestValidateDescription:
    """Tests for description field validation."""

    def test_valid_description(self) -> None:
        assert validate_description("A valid description") == []

    def test_valid_at_1024_chars(self) -> None:
        assert validate_description("A" * 1024) == []

    def test_missing_description(self) -> None:
        errors = validate_description(None)
        assert any("Missing required field" in e for e in errors)

    def test_empty_description(self) -> None:
        errors = validate_description("")
        assert any("Missing required field" in e for e in errors)

    def test_whitespace_only_description(self) -> None:
        errors = validate_description("   ")
        assert any("Missing required field" in e for e in errors)

    def test_exceeds_1024_characters(self) -> None:
        errors = validate_description("A" * 1025)
        assert any("exceeds 1024 characters" in e for e in errors)
        assert any("found 1025" in e for e in errors)

    def test_xml_tags_rejected(self) -> None:
        errors = validate_description("This has <b>XML tags</b> in it")
        assert any("contains XML tags" in e for e in errors)

    def test_no_xml_false_positive_on_angle_brackets_in_text(self) -> None:
        # Verify the function runs without error on angle brackets
        validate_description("If a < b then use it")


# ---------------------------------------------------------------------------
# validate_model
# ---------------------------------------------------------------------------


class TestValidateModel:
    """Tests for model field validation."""

    def test_valid_alias_sonnet(self) -> None:
        assert validate_model("claude-sonnet-4-6") == []

    def test_valid_alias_opus(self) -> None:
        assert validate_model("claude-opus-4-6") == []

    def test_valid_alias_haiku(self) -> None:
        assert validate_model("claude-haiku-4-5") == []

    def test_invalid_alias_sonnet_4_5(self) -> None:
        # claude-sonnet-4-5 is deprecated for the current Sonnet tier.
        # Older back-compat aliases (claude-sonnet-4-0, claude-3-7-sonnet-latest)
        # remain accepted until those skills are migrated.
        errors = validate_model("claude-sonnet-4-5")
        assert any("Invalid model identifier" in e for e in errors)

    def test_invalid_alias_opus_4_5(self) -> None:
        # claude-opus-4-5 is deprecated for the current Opus tier; Opus is now 4-6.
        errors = validate_model("claude-opus-4-5")
        assert any("Invalid model identifier" in e for e in errors)

    def test_valid_cli_shortcut(self) -> None:
        assert validate_model("sonnet") == []
        assert validate_model("opus") == []
        assert validate_model("haiku") == []

    def test_valid_dated_snapshot_sonnet_4_6(self) -> None:
        assert validate_model("claude-sonnet-4-6-20251015") == []

    def test_valid_dated_snapshot_opus_4_6(self) -> None:
        assert validate_model("claude-opus-4-6-20251015") == []

    def test_valid_dated_snapshot_haiku_4_5(self) -> None:
        assert validate_model("claude-haiku-4-5-20250801") == []

    def test_invalid_dated_snapshot_sonnet_4_5(self) -> None:
        # Sonnet 4.5 dated snapshots are no longer accepted.
        errors = validate_model("claude-sonnet-4-5-20250929")
        assert any("Invalid model identifier" in e for e in errors)

    def test_invalid_dated_snapshot_haiku_4_6(self) -> None:
        # Haiku is pinned to 4.5; 4.6 snapshots must not validate.
        errors = validate_model("claude-haiku-4-6-20251015")
        assert any("Invalid model identifier" in e for e in errors)

    def test_none_model_optional(self) -> None:
        assert validate_model(None) == []

    def test_empty_model_optional(self) -> None:
        assert validate_model("") == []

    def test_invalid_model_identifier(self) -> None:
        errors = validate_model("invalid-model-name")
        assert any("Invalid model identifier" in e for e in errors)

    def test_invalid_dated_snapshot_format(self) -> None:
        errors = validate_model("claude-sonnet-4-6-abc")
        assert any("Invalid model identifier" in e for e in errors)


# ---------------------------------------------------------------------------
# validate_allowed_tools
# ---------------------------------------------------------------------------


class TestValidateAllowedTools:
    """Tests for allowed-tools field validation."""

    def test_valid_tools_lowercase(self) -> None:
        # Copilot CLI naming.
        assert validate_allowed_tools("bash,view,edit") == []

    def test_valid_tools_pascal_case(self) -> None:
        # Claude Code canonical naming.
        assert validate_allowed_tools("Read,Write,Edit,Glob,Grep") == []

    def test_valid_tools_pascal_case_extended(self) -> None:
        # Extended Claude Code tool surface used by skills under .claude/skills/.
        assert validate_allowed_tools("Bash,Task,WebFetch,WebSearch,NotebookEdit") == []

    def test_none_is_optional(self) -> None:
        assert validate_allowed_tools(None) == []

    def test_empty_is_optional(self) -> None:
        assert validate_allowed_tools("") == []

    def test_wildcard_allowed(self) -> None:
        assert validate_allowed_tools("bash,mcp*") == []

    def test_command_prefix_wildcard_allowed(self) -> None:
        # `Bash(pwsh:*)` pattern from
        # .project-toolkit/analysis/claude-code-skill-frontmatter-2026.md.
        assert validate_allowed_tools("Bash(pwsh:*),Bash(git:*),Read") == []

    def test_unknown_tool_rejected(self) -> None:
        errors = validate_allowed_tools("bash,invalid-tool-name")
        assert any("Unknown tools" in e for e in errors)
        assert any("invalid-tool-name" in e for e in errors)

    def test_all_valid_tools_accepted(self) -> None:
        from scripts.validation.skill_frontmatter import VALID_TOOLS

        all_tools = ",".join(VALID_TOOLS)
        assert validate_allowed_tools(all_tools) == []

    def test_decommissioned_forgetful_server_root_rejected(self) -> None:
        """Issue #5574: `forgetful` was an MCP server root in VALID_TOOLS.

        The server is decommissioned, so a skill naming it as a tool root
        declares a capability no harness can grant.
        """
        errors = validate_allowed_tools("Read,forgetful")

        assert any("Unknown tools" in e for e in errors)
        assert any("forgetful" in e for e in errors)

    def test_live_mcp_server_roots_still_accepted(self) -> None:
        """Control: the two roots `.mcp.json` still configures are untouched.

        Without this, dropping every MCP root would also pass the test above.
        """
        assert validate_allowed_tools("Read,serena,deepwiki") == []

    def test_wildcard_grants_bypass_the_root_allow_list_entirely(self) -> None:
        """Documents the limit of the check above, measured not assumed.

        `validate_allowed_tools` skips any entry containing `*` before the
        VALID_TOOLS lookup, so `mcp__forgetful__*` and its Copilot respelling
        `forgetful/*` are accepted no matter what VALID_TOOLS holds. Removing
        the root closes the bare-name case only. The wildcard case is guarded
        per file instead, by the contract tests on the research command and on
        the context-gather and curating-memories skills.
        """
        assert validate_allowed_tools("Read,mcp__forgetful__*") == []
        assert validate_allowed_tools("Read,forgetful/*") == []


# ---------------------------------------------------------------------------
# get_skill_files
# ---------------------------------------------------------------------------


class TestGetSkillFiles:
    """Tests for SKILL.md file discovery."""

    def test_changed_files_filters_to_skill_md(self, tmp_path: Path) -> None:
        skill_dir = tmp_path / ".claude" / "skills" / "test"
        skill_dir.mkdir(parents=True)
        skill_file = skill_dir / "SKILL.md"
        skill_file.write_text("---\nname: test\n---")

        result = get_skill_files(
            path=str(tmp_path),
            changed_files=[
                str(skill_file),
                str(tmp_path / "other.md"),
            ],
        )
        assert len(result) == 1
        assert result[0] == skill_file

    def test_changed_files_includes_copilot_skill_mirror(self, tmp_path: Path) -> None:
        skill_dir = tmp_path / "src" / "copilot-cli" / "skills" / "test"
        skill_dir.mkdir(parents=True)
        skill_file = skill_dir / "SKILL.md"
        skill_file.write_text("---\nname: test\ndescription: Test\n---")

        result = get_skill_files(
            path=str(tmp_path),
            changed_files=[str(skill_file)],
        )
        assert result == [skill_file]

    def test_changed_files_match_skill_paths_case_insensitively(self, tmp_path: Path) -> None:
        skill_dir = tmp_path / "SRC" / "Copilot-CLI" / "Skills" / "test"
        skill_dir.mkdir(parents=True)
        skill_file = skill_dir / "SKILL.md"
        skill_file.write_text("---\nname: test\ndescription: Test\n---")

        result = get_skill_files(
            path=str(tmp_path),
            changed_files=[str(skill_file)],
        )
        assert result == [skill_file]

    def test_changed_files_reject_nested_skill_path_prefix(self, tmp_path: Path) -> None:
        skill_dir = tmp_path / "nested" / ".claude" / "skills" / "test"
        skill_dir.mkdir(parents=True)
        skill_file = skill_dir / "SKILL.md"
        skill_file.write_text("---\nname: test\ndescription: Test\n---")

        result = get_skill_files(
            path=str(tmp_path),
            changed_files=[str(skill_file)],
        )
        assert result == []

    def test_changed_files_no_match(self, capsys: pytest.CaptureFixture[str]) -> None:
        result = get_skill_files(
            path=".",
            changed_files=["README.md", "other.txt"],
        )
        assert result == []
        assert "No SKILL.md files" in capsys.readouterr().out

    def test_directory_scan(self, tmp_path: Path) -> None:
        skill_dir = tmp_path / ".claude" / "skills" / "one"
        skill_dir.mkdir(parents=True)
        (skill_dir / "SKILL.md").write_text("test")

        skill_dir2 = tmp_path / ".claude" / "skills" / "two"
        skill_dir2.mkdir(parents=True)
        (skill_dir2 / "SKILL.md").write_text("test")

        result = get_skill_files(path=str(tmp_path / ".claude" / "skills"))
        assert len(result) == 2

    def test_nonexistent_path(self, capsys: pytest.CaptureFixture[str]) -> None:
        result = get_skill_files(path="/nonexistent/path")
        assert result == []
        assert "Path not found" in capsys.readouterr().out

    def test_single_file_path(self, tmp_path: Path) -> None:
        skill_file = tmp_path / "SKILL.md"
        skill_file.write_text("test")
        result = get_skill_files(path=str(skill_file))
        assert len(result) == 1

    def test_non_skill_file_rejected(
        self, tmp_path: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        other_file = tmp_path / "README.md"
        other_file.write_text("test")
        result = get_skill_files(path=str(other_file))
        assert result == []
        assert "not a SKILL.md file" in capsys.readouterr().out

    def test_staged_only_with_no_git(self) -> None:
        with patch(
            "scripts.validation.skill_frontmatter.subprocess.run",
            side_effect=FileNotFoundError,
        ):
            result = get_skill_files(path=".", staged_only=True)
            assert result == []


# ---------------------------------------------------------------------------
# validate_skill_file
# ---------------------------------------------------------------------------


class TestValidateSkillFile:
    """Tests for single file validation."""

    def test_valid_file(self, tmp_path: Path) -> None:
        skill_file = tmp_path / "test-skill" / "SKILL.md"
        skill_file.parent.mkdir()
        skill_file.write_text(
            "---\nname: test-skill\ndescription: A test skill\n"
            "version: 1.0.0\nlicense: MIT\n---\n# Body",
            encoding="utf-8",
        )
        result = validate_skill_file(skill_file)
        assert result.passed is True
        assert not result.errors

    def test_empty_file(self, tmp_path: Path) -> None:
        skill_file = tmp_path / "SKILL.md"
        skill_file.write_text("")
        result = validate_skill_file(skill_file)
        assert result.passed is False
        assert any("empty or unreadable" in e for e in result.errors)

    def test_invalid_name_reports_error(self, tmp_path: Path) -> None:
        skill_file = tmp_path / "SKILL.md"
        skill_file.write_text("---\nname: Invalid-Name\ndescription: Test\n---")
        result = validate_skill_file(skill_file)
        assert result.passed is False
        assert any("Invalid name format" in e for e in result.errors)

    def test_multiple_violations(self, tmp_path: Path) -> None:
        desc = "A" * 1025
        skill_file = tmp_path / "SKILL.md"
        skill_file.write_text(
            f"---\nname: Invalid-Name\ndescription: <b>{desc}</b>\nmodel: invalid-model\n---"
        )
        result = validate_skill_file(skill_file)
        assert result.passed is False
        assert any("Invalid name format" in e for e in result.errors)
        assert any("exceeds 1024" in e for e in result.errors)
        assert any("XML tags" in e for e in result.errors)
        assert any("Invalid model" in e for e in result.errors)

    def test_valid_with_all_optional_fields(self, tmp_path: Path) -> None:
        skill_file = tmp_path / "full-skill" / "SKILL.md"
        skill_file.parent.mkdir()
        skill_file.write_text(
            "---\nname: full-skill\n"
            "description: Full skill with all fields\n"
            "model: claude-sonnet-4-6\n"
            "allowed-tools:\n  - bash\n  - edit\n"
            "compatibility: Requires git\n"
            "version: 1.0.0\nlicense: MIT\n---",
            encoding="utf-8",
        )
        result = validate_skill_file(skill_file)
        assert result.passed is True

    def test_argument_hint_array_reports_error(self, tmp_path: Path) -> None:
        skill_file = tmp_path / "SKILL.md"
        skill_file.write_text(
            "---\nname: bad-hint\n"
            "description: Skill with bad hint\n"
            "argument-hint:\n  - branch-or-pr-number\n---"
        )
        result = validate_skill_file(skill_file)
        assert result.passed is False
        assert any("argument-hint must be a string" in e for e in result.errors)

    def test_frontmatter_only_no_body(self, tmp_path: Path) -> None:
        skill_file = tmp_path / "no-content" / "SKILL.md"
        skill_file.parent.mkdir()
        skill_file.write_text(
            "---\nname: no-content\ndescription: Skill with no content after frontmatter\n"
            "version: 1.0.0\nlicense: MIT\n---",
            encoding="utf-8",
        )
        result = validate_skill_file(skill_file)
        assert result.passed is True


# ---------------------------------------------------------------------------
# main / CLI
# ---------------------------------------------------------------------------


class TestMain:
    """Tests for main() entry point and CLI behavior."""

    def test_no_files_found_returns_0(
        self, tmp_path: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        exit_code = main(["--path", str(tmp_path)])
        assert exit_code == 0
        assert "No SKILL.md files found" in capsys.readouterr().out

    def test_valid_file_ci_mode_returns_0(self, tmp_path: Path) -> None:
        skill_dir = tmp_path / ".claude" / "skills" / "ok-skill"
        skill_dir.mkdir(parents=True)
        (skill_dir / "SKILL.md").write_text(
            "---\nname: ok-skill\ndescription: Valid\nversion: 1.0.0\nlicense: MIT\n---",
            encoding="utf-8",
        )
        exit_code = main(
            [
                "--path",
                str(tmp_path / ".claude" / "skills"),
                "--ci",
            ]
        )
        assert exit_code == 0

    def test_invalid_file_ci_mode_returns_1(self, tmp_path: Path) -> None:
        skill_dir = tmp_path / ".claude" / "skills" / "bad"
        skill_dir.mkdir(parents=True)
        (skill_dir / "SKILL.md").write_text("---\nname: BAD-NAME\ndescription: Test\n---")
        exit_code = main(
            [
                "--path",
                str(tmp_path / ".claude" / "skills"),
                "--ci",
            ]
        )
        assert exit_code == 1

    def test_invalid_file_local_mode_returns_0(
        self,
        tmp_path: Path,
        capsys: pytest.CaptureFixture[str],
    ) -> None:
        skill_dir = tmp_path / ".claude" / "skills" / "bad"
        skill_dir.mkdir(parents=True)
        (skill_dir / "SKILL.md").write_text("---\nname: BAD-NAME\ndescription: Test\n---")
        exit_code = main(["--path", str(tmp_path / ".claude" / "skills")])
        assert exit_code == 0
        assert "not running in CI mode" in capsys.readouterr().out

    def test_multiple_files_summary(
        self, tmp_path: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        for name in ("one", "two"):
            skill_dir = tmp_path / ".claude" / "skills" / name
            skill_dir.mkdir(parents=True)
            (skill_dir / "SKILL.md").write_text(
                f"---\nname: {name}\ndescription: Skill {name}\nversion: 1.0.0\nlicense: MIT\n---",
                encoding="utf-8",
            )
        exit_code = main(
            [
                "--path",
                str(tmp_path / ".claude" / "skills"),
                "--ci",
            ]
        )
        assert exit_code == 0
        output = capsys.readouterr().out
        assert "Found 2 SKILL.md file(s)" in output
        assert "Passed: 2" in output

    def test_mixed_results_summary(
        self, tmp_path: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        valid_dir = tmp_path / ".claude" / "skills" / "valid-skill"
        valid_dir.mkdir(parents=True)
        (valid_dir / "SKILL.md").write_text(
            "---\nname: valid-skill\ndescription: Valid test skill\n"
            "version: 1.0.0\nlicense: MIT\n---",
            encoding="utf-8",
        )
        invalid_dir = tmp_path / ".claude" / "skills" / "invalid"
        invalid_dir.mkdir(parents=True)
        (invalid_dir / "SKILL.md").write_text(
            "---\nname: Invalid-Skill\ndescription: Invalid test skill\n---"
        )
        exit_code = main(
            [
                "--path",
                str(tmp_path / ".claude" / "skills"),
                "--ci",
            ]
        )
        assert exit_code == 1
        output = capsys.readouterr().out
        assert "Passed: 1" in output
        assert "Failed: 1" in output

    def test_changed_files_arg(self, tmp_path: Path) -> None:
        skill_dir = tmp_path / ".claude" / "skills" / "ok-skill"
        skill_dir.mkdir(parents=True)
        skill_file = skill_dir / "SKILL.md"
        skill_file.write_text(
            "---\nname: ok-skill\ndescription: Valid\nversion: 1.0.0\nlicense: MIT\n---",
            encoding="utf-8",
        )
        exit_code = main(
            [
                "--path",
                str(tmp_path),
                "--ci",
                "--changed-files",
                str(skill_file),
            ]
        )
        assert exit_code == 0


class TestBuildParser:
    """Tests for argument parser construction."""

    def test_defaults(self) -> None:
        parser = build_parser()
        args = parser.parse_args([])
        assert args.path is None
        assert args.ci is False
        assert args.staged_only is False
        assert args.changed_files is None

    def test_ci_flag(self) -> None:
        parser = build_parser()
        args = parser.parse_args(["--ci"])
        assert args.ci is True

    def test_env_var_defaults(self) -> None:
        with patch.dict(
            "os.environ",
            {"SKILL_PATH": "/custom/path", "CI": "true"},
        ):
            parser = build_parser()
            args = parser.parse_args([])
            assert args.path == "/custom/path"
            assert args.ci is True


# ---------------------------------------------------------------------------
# Default corpus (Issue #4015 sibling defect)
# ---------------------------------------------------------------------------


class TestDefaultCorpus:
    """The default full scan covers every skill tree, not just `.claude/skills`.

    `_SKILL_FILE_PATTERN` has always matched both trees for the staged and
    changed-files branches, while `--path` defaulted to `.claude/skills` alone.
    A default run therefore measured 98 of 209 SKILL.md bodies and printed "All
    skill frontmatter validated successfully!", a whole-corpus sentence derived
    from 47% of the corpus. The pre-PR gate and the corpus test both run that
    default, so it must cover every shipped tree.
    """

    _VALID = (
        "---\nname: alpha\ndescription: A valid skill.\nversion: 1.0.0\nlicense: MIT\n---\nBody\n"
    )
    _INVALID = (
        "---\nname: Not A Valid Name\ndescription: Bad name.\n"
        "version: 1.0.0\nlicense: MIT\n---\nBody\n"
    )

    @staticmethod
    def _write_skill(root: Path, prefix: str, name: str, body: str) -> Path:
        target = root / prefix / name / "SKILL.md"
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(body, encoding="utf-8")
        return target

    def _fake_root(self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
        monkeypatch.delenv("SKILL_PATH", raising=False)
        monkeypatch.setattr(_sf_mod, "_PROJECT_ROOT", tmp_path)
        return tmp_path

    def test_default_scan_covers_both_trees(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
    ) -> None:
        root = self._fake_root(tmp_path, monkeypatch)
        self._write_skill(root, ".claude/skills", "alpha", self._VALID)
        self._write_skill(root, "src/copilot-cli/skills", "beta", self._VALID)

        exit_code = main([])

        assert exit_code == 0
        out = capsys.readouterr().out
        assert "Found 2 SKILL.md file(s)" in out
        assert "  Total:  2" in out

    def test_malformed_frontmatter_in_mirror_tree_only_fails_ci(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        # The regression guard. Against the single-tree default this returned 0
        # because the mirror body was never opened.
        root = self._fake_root(tmp_path, monkeypatch)
        self._write_skill(root, ".claude/skills", "alpha", self._VALID)
        self._write_skill(root, "src/copilot-cli/skills", "bad", self._INVALID)

        assert main(["--ci"]) == 1

    def test_explicit_path_still_narrows_the_scan(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        root = self._fake_root(tmp_path, monkeypatch)
        self._write_skill(root, ".claude/skills", "alpha", self._VALID)
        self._write_skill(root, "src/copilot-cli/skills", "bad", self._INVALID)

        assert main(["--ci", "--path", str(root / ".claude" / "skills")]) == 0

    def test_skill_path_env_var_still_narrows_the_scan(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        root = self._fake_root(tmp_path, monkeypatch)
        self._write_skill(root, ".claude/skills", "alpha", self._VALID)
        self._write_skill(root, "src/copilot-cli/skills", "bad", self._INVALID)
        monkeypatch.setenv("SKILL_PATH", str(root / ".claude" / "skills"))

        assert main(["--ci"]) == 0

    def test_absent_tree_is_named_and_survivor_is_still_measured(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
    ) -> None:
        root = self._fake_root(tmp_path, monkeypatch)
        self._write_skill(root, ".claude/skills", "alpha", self._VALID)

        exit_code = main(["--ci"])

        assert exit_code == 0
        out = capsys.readouterr().out
        assert "Scanning skill trees: .claude/skills" in out
        absent = out.split("absent, not scanned: ", 1)[1].splitlines()[0]
        assert absent.split(", ") == [
            "src/claude/skills",
            "src/copilot-cli/skills",
            "src/codex/skills",
            "src/cursor/skills",
            "src/muse/skills",
            "src/hermes",
        ]
        assert "  Total:  1" in out

    @pytest.mark.parametrize(
        "prefix",
        ["src/codex/skills", "src/cursor/skills", "src/muse/skills", "src/hermes/pack-a/skills"],
    )
    def test_default_scan_fails_on_a_bad_copy_in_each_generated_tree(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, prefix: str
    ) -> None:
        # ADR-115 debate log 4: no scanner read these trees, so a copy that lost
        # its version passed everywhere.
        root = self._fake_root(tmp_path, monkeypatch)
        self._write_skill(root, ".claude/skills", "alpha", self._VALID)
        self._write_skill(
            root, prefix, "alpha", "---\nname: alpha\ndescription: d\nlicense: MIT\n---\n"
        )

        assert main(["--ci"]) == 1

    @pytest.mark.parametrize(
        ("path", "matched"),
        [
            ("src/hermes/project-toolkit-authoring/skills/skillforge/SKILL.md", True),
            ("src/cursor/skills/alpha/SKILL.md", True),
            ("src/codex/skills/alpha/SKILL.md", True),
            ("src/muse/skills/alpha/SKILL.md", True),
            ("src/hermes/alpha/SKILL.md", False),
            ("src/other/skills/alpha/SKILL.md", False),
        ],
    )
    def test_changed_file_pattern_matches_every_scanned_tree(
        self, path: str, matched: bool
    ) -> None:
        assert _sf_mod._is_skill_file_path(path) is matched

    def test_no_trees_present_reports_nothing_found(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
    ) -> None:
        self._fake_root(tmp_path, monkeypatch)

        exit_code = main(["--ci"])

        assert exit_code == 0
        out = capsys.readouterr().out
        assert "(none present)" in out
        assert "No SKILL.md files found to validate." in out

    def test_default_corpus_files_is_anchored_on_project_root(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        # cwd-independence (.claude/rules/ci-scripts.md MUST-8).
        root = self._fake_root(tmp_path, monkeypatch)
        self._write_skill(root, ".claude/skills", "alpha", self._VALID)
        self._write_skill(root, "src/copilot-cli/skills", "beta", self._VALID)
        (root / "src").mkdir(parents=True, exist_ok=True)
        monkeypatch.chdir(root / "src")

        found = _sf_mod.default_corpus_files()

        assert {path.parent.name for path in found} == {"alpha", "beta"}

    def test_changed_files_branch_survives_a_none_path(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        # --changed-files used to build `Path(args.path)` unconditionally, which
        # is a TypeError once the default is None.
        self._fake_root(tmp_path, monkeypatch)
        skill = self._write_skill(tmp_path, ".claude/skills", "alpha", self._VALID)

        assert main(["--ci", "--changed-files", str(skill)]) == 0

    def test_display_path_is_repo_relative_from_a_subdirectory(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
    ) -> None:
        # The corpus is _PROJECT_ROOT-anchored and absolute, so a cwd-only
        # display fell back to the absolute path from any subdirectory.
        root = self._fake_root(tmp_path, monkeypatch)
        self._write_skill(root, ".claude/skills", "alpha", self._VALID)
        (root / "src").mkdir(parents=True, exist_ok=True)
        monkeypatch.chdir(root / "src")

        main([])

        out = capsys.readouterr().out
        assert "Checking: .claude/skills/alpha/SKILL.md" in out.replace("\\", "/")
        assert str(root) not in out

    def test_display_path_falls_back_to_absolute_outside_both_roots(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        # Edge case: a file under neither _PROJECT_ROOT nor cwd keeps its
        # absolute path rather than being mangled into a relative one.
        monkeypatch.setattr(_sf_mod, "_PROJECT_ROOT", tmp_path / "elsewhere")
        outside = tmp_path / "outside" / "SKILL.md"
        outside.parent.mkdir(parents=True, exist_ok=True)

        assert _sf_mod._relative_display(outside) == outside


def test_tools_with_documented_permission_rules() -> None:
    # https://code.claude.com/docs/en/permissions, read 2026-12-31.
    tools = ["PowerShell", "PowerShell(Get-ChildItem)", "Agent(Explore)", "Monitor", "Skill"]
    expect_equal(validate_allowed_tools(tools), [])
    expect_equal(validate_allowed_tools(" ".join(tools)), [])
