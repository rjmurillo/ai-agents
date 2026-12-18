"""Tests for scripts/build_lean_plugin.py."""

from __future__ import annotations

import json
import re
import shutil
from typing import TYPE_CHECKING

import pytest

from scripts import build_lean_plugin as lean
from scripts.lean_copy import tree_digest
from tests.lean_build_helpers import (
    DIGEST_HEX_LENGTH,
    EXIT_CONFIG,
    EXIT_LOGIC,
    EXIT_OK,
    KEY,
    KEY_ON,
    SKILL_BODY,
    expect,
    expect_equal,
    frontmatter_of,
    make_plugin,
    read_marketplace,
    run_build,
)

if TYPE_CHECKING:
    from pathlib import Path


# --- set_user_started --------------------------------------------------------


def test_continued_value_exits_1_and_leaves_out_empty(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    text = "---\nname: a\ndisable-model-invocation:\n  false\n---\n"
    src = make_plugin(tmp_path / "src", {"a": text})
    out = tmp_path / "out"
    expect_equal(run_build(src, out), EXIT_LOGIC)
    expect("the error does not give the reason", ok="would change" in capsys.readouterr().err)
    expect_equal(list(out.iterdir()), [])


# --- build and main ----------------------------------------------------------


def test_build_writes_marketplace_and_lean_skills(tmp_path: Path) -> None:
    src = make_plugin(
        tmp_path / "src",
        {"build": "---\nname: build\n---\nB\n", "test": "---\nname: test\n---\nT\n"},
    )
    out = tmp_path / "out"
    expect_equal(run_build(src, out), EXIT_OK)

    market = read_marketplace(out)
    expect_equal(market["name"], "ai-agents-lean")
    plugins = market["plugins"]
    if not isinstance(plugins, list) or not plugins or not isinstance(plugins[0], dict):
        pytest.fail(f"marketplace plugins is not a list of objects: {plugins!r}")
    expect_equal(plugins[0]["name"], "project-toolkit")
    expect_equal(plugins[0]["source"], "./project-toolkit")

    plugin = out / "project-toolkit"
    for name in ("build", "test"):
        fm = frontmatter_of((plugin / "skills" / name / "SKILL.md").read_text(encoding="utf-8"))
        expect_equal(fm, {"name": name, KEY: True})
    analyst = (plugin / "agents" / "analyst.md").read_text(encoding="utf-8")
    expect_equal(analyst, "---\nname: analyst\n---\nbody\n")
    expect("plugin.json was not copied", ok=(plugin / ".claude-plugin" / "plugin.json").is_file())
    # Source is not changed.
    source_skill = (src / "skills" / "build" / "SKILL.md").read_text(encoding="utf-8")
    expect("the source SKILL.md was changed", ok=KEY not in source_skill)


def test_build_json_summary_and_stable_digest(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    src = make_plugin(tmp_path / "src", {"build": SKILL_BODY})
    expect_equal(run_build(src, tmp_path / "o1", "--json"), EXIT_OK)
    first = json.loads(capsys.readouterr().out)
    expect_equal(run_build(src, tmp_path / "o2", "--json"), EXIT_OK)
    second = json.loads(capsys.readouterr().out)
    expect_equal(first["skills_user_started"], 1)
    expect_equal(len(first["plugin_tree_sha256"]), DIGEST_HEX_LENGTH)
    expect_equal(first["plugin_tree_sha256"], second["plugin_tree_sha256"])


def test_json_summary_keys(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    src = make_plugin(tmp_path / "src", {"build": SKILL_BODY})
    expect_equal(run_build(src, tmp_path / "out", "--json"), EXIT_OK)
    summary = json.loads(capsys.readouterr().out)
    expect_equal(
        sorted(summary),
        [
            "install_hints_rewritten",
            "marketplace",
            "plugin",
            "plugin_dir",
            "plugin_tree_sha256",
            "skills_user_started",
        ],
    )


def test_digest_changes_with_content(tmp_path: Path) -> None:
    a = tmp_path / "a"
    a.mkdir()
    (a / "f").write_text("1", encoding="utf-8")
    before = tree_digest(a)
    (a / "f").write_text("2", encoding="utf-8")
    expect("the digest did not change with the content", ok=tree_digest(a) != before)


def test_bad_skill_exits_1_and_leaves_out_empty(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    src = make_plugin(
        tmp_path / "src", {"good": "---\nname: good\n---\n", "zbad": "no frontmatter\n"}
    )
    out = tmp_path / "out"
    expect_equal(run_build(src, out), EXIT_LOGIC)
    expect("the error does not name the file", ok="skills/zbad/SKILL.md" in capsys.readouterr().err)
    expect_equal(list(out.iterdir()), [])


def test_non_empty_out_exits_2(tmp_path: Path) -> None:
    src = make_plugin(tmp_path / "src", {"build": SKILL_BODY})
    out = tmp_path / "out"
    out.mkdir()
    (out / "keep").write_text("x", encoding="utf-8")
    expect_equal(run_build(src, out), EXIT_CONFIG)
    expect_equal([p.name for p in out.iterdir()], ["keep"])


def test_out_inside_source_exits_2(tmp_path: Path) -> None:
    src = make_plugin(tmp_path / "src", {"build": SKILL_BODY})
    expect_equal(run_build(src, src / "lean-output"), EXIT_CONFIG)
    expect("the output folder was made inside the source", ok=not (src / "lean-output").exists())


def test_digest_failure_exits_1_and_leaves_out_empty(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    src = make_plugin(tmp_path / "src", {"build": SKILL_BODY})
    out = tmp_path / "out"

    def _fail(_root: Path) -> str:
        raise PermissionError(str(_root))

    monkeypatch.setattr(lean, "tree_digest", _fail)
    expect_equal(run_build(src, out), EXIT_LOGIC)
    expect_equal(list(out.iterdir()), [])


def test_unreadable_manifest_exits_2(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    src = make_plugin(tmp_path / "src", {"build": SKILL_BODY})
    out = tmp_path / "out"

    def _fail(_source: Path) -> str:
        raise PermissionError(str(_source))

    monkeypatch.setattr(lean, "_check_source", _fail)
    expect_equal(run_build(src, out), EXIT_CONFIG)
    expect("no error line was printed", ok="error:" in capsys.readouterr().err)
    expect("--out was made after a read error", ok=not out.exists())


def test_out_mkdir_failure_exits_1(tmp_path: Path) -> None:
    src = make_plugin(tmp_path / "src", {"build": SKILL_BODY})
    blocker = tmp_path / "file"
    blocker.write_text("x", encoding="utf-8")
    expect_equal(run_build(src, blocker / "out"), EXIT_LOGIC)


def test_build_keeps_existing_output_it_did_not_write(tmp_path: Path) -> None:
    src = make_plugin(tmp_path / "src", {"build": SKILL_BODY})
    out = tmp_path / "out"
    (out / "project-toolkit").mkdir(parents=True)
    (out / ".claude-plugin").mkdir()
    (out / ".claude-plugin" / "keep").write_text("x", encoding="utf-8")
    with pytest.raises(FileExistsError, match=re.escape("nothing was written")):
        lean.build(src, out)
    expect("an existing folder was removed", ok=(out / ".claude-plugin" / "keep").is_file())
    expect("an existing folder was removed", ok=(out / "project-toolkit").is_dir())


def test_cleanup_keeps_a_folder_another_build_made(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    src = make_plugin(tmp_path / "src", {"build": SKILL_BODY})
    out = tmp_path / "out"
    other = out / ".claude-plugin" / "other"

    def _race(*_args: str, **_kwargs: str) -> None:
        other.parent.mkdir()
        other.write_text("x", encoding="utf-8")
        raise PermissionError(str(other))

    monkeypatch.setattr(shutil, "copytree", _race)
    with pytest.raises(PermissionError, match=re.escape(str(other))):
        lean.build(src, out)
    expect("another build's folder was removed", ok=other.is_file())
    expect("the staging folder was left", ok=not (out / ".project-toolkit.partial").exists())


def test_missing_plugin_exits_2(tmp_path: Path) -> None:
    expect_equal(run_build(tmp_path / "nope", tmp_path / "out"), EXIT_CONFIG)


def test_real_plugin_every_skill_gets_the_key(tmp_path: Path) -> None:
    out = tmp_path / "out"
    expect_equal(lean.main(["--out", str(out)]), EXIT_OK)
    skills = sorted((lean.DEFAULT_SOURCE / "skills").glob("*/SKILL.md"))
    expect("the real plugin has no skills", ok=bool(skills))
    for skill_md in skills:
        lean_md = out / "project-toolkit" / "skills" / skill_md.parent.name / "SKILL.md"
        expect_equal(frontmatter_of(lean_md.read_text(encoding="utf-8"))[KEY], KEY_ON)


def test_help_states_the_chaining_limit(capsys: pytest.CaptureFixture[str]) -> None:
    with pytest.raises(SystemExit) as stop:
        lean.main(["--help"])
    expect_equal(stop.value.code, EXIT_OK)
    output = capsys.readouterr().out
    expect("the slash command must stay intact", ok="/project-toolkit:<skill>" in output)
    shown = "".join(output.split())
    for fact in (
        "Claude Code refuses a Skill tool call",
        "not to do the work another way",
        "The full plugin is the default install",
        "docs/installation.md, Lean profile",
    ):
        expect(f"--help does not say: {fact}", ok="".join(fact.split()) in shown)


def lean_profile_section(guide: str) -> str:
    """Cut the lean profile section out of the install guide.

    Returns:
        The text from the section heading to the next heading of its level or above.
    """
    return re.split(r"\n#{1,3} ", guide.split("### Lean profile", 1)[1], maxsplit=1)[0]


def test_the_limit_note_points_to_a_section_that_exists() -> None:
    guide = (lean.REPO_ROOT / "docs" / "installation.md").read_text(encoding="utf-8")
    expect("docs/installation.md has no lean profile section", ok="### Lean profile" in guide)
    section = lean_profile_section(guide)
    expect("the lean profile section lost the refusal text", ok="Do not replicate" in section)


def test_the_lean_profile_section_ends_at_the_next_section() -> None:
    guide = "### Lean profile (opt-in)\n\nThe limit.\n\n## Uninstallation\n\nDo not replicate\n"
    section = lean_profile_section(guide)
    expect(f"the section runs into the next one: {section!r}", ok="Do not replicate" not in section)
    expect(f"the section lost its own text: {section!r}", ok="The limit." in section)
