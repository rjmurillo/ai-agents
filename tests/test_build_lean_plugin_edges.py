"""Tests for the lean plugin build: UTF-8 refusals, hints, plain output, and bad input."""

from __future__ import annotations

import json
import re
import shlex
from typing import TYPE_CHECKING

import pytest

from scripts import build_lean_plugin as lean
from scripts.lean_copy import tree_digest
from tests.lean_build_helpers import (
    EXIT_CONFIG,
    EXIT_LOGIC,
    EXIT_OK,
    HINTS_IN_FIXTURE,
    SKILL_BODY,
    expect,
    expect_equal,
    make_plugin,
    read_marketplace,
    run_build,
)

if TYPE_CHECKING:
    from pathlib import Path


def test_non_utf8_skill_exits_1_and_leaves_out_empty(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    src = make_plugin(tmp_path / "src", {"good": "---\nname: good\n---\n"})
    (src / "skills" / "zbin").mkdir()
    (src / "skills" / "zbin" / "SKILL.md").write_bytes(b"---\nname: \xff\n---\n")
    out = tmp_path / "out"
    expect_equal(run_build(src, out), EXIT_LOGIC)
    expect(
        "the error does not name the file",
        ok="skills/zbin/SKILL.md: not UTF-8" in capsys.readouterr().err,
    )
    expect_equal(list(out.iterdir()), [])
    # A rerun to the same --out is not blocked by a leftover staging folder.
    (src / "skills" / "zbin" / "SKILL.md").write_bytes(b"---\nname: zbin\n---\n")
    expect_equal(run_build(src, out), EXIT_OK)


def test_non_utf8_hook_file_exits_1_and_leaves_out_empty(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    src = make_plugin(tmp_path / "src", {"build": SKILL_BODY})
    (src / "hooks").mkdir()
    (src / "hooks" / "hooks.json").write_bytes(b'{"a": "\xff"}')
    out = tmp_path / "out"
    expect_equal(run_build(src, out), EXIT_LOGIC)
    expect(
        "the error does not name the hook file",
        ok="hooks/hooks.json: not UTF-8" in capsys.readouterr().err,
    )
    expect_equal(list(out.iterdir()), [])


def test_out_is_a_file_exits_2(tmp_path: Path) -> None:
    src = make_plugin(tmp_path / "src", {"build": SKILL_BODY})
    out = tmp_path / "out"
    out.write_text("x", encoding="utf-8")
    expect_equal(run_build(src, out), EXIT_CONFIG)


def test_digest_ignores_bytecode(tmp_path: Path) -> None:
    a = tmp_path / "a"
    (a / "pkg").mkdir(parents=True)
    (a / "pkg" / "m.py").write_text("x = 1\n", encoding="utf-8")
    before = tree_digest(a)
    (a / "pkg" / "__pycache__").mkdir()
    (a / "pkg" / "__pycache__" / "m.cpython-314.pyc").write_bytes(b"\0")
    (a / "pkg" / "n.pyc").write_bytes(b"\0")
    expect_equal(tree_digest(a), before)


def test_owner_comes_from_manifest_author(tmp_path: Path) -> None:
    src = make_plugin(tmp_path / "src", {"build": SKILL_BODY})
    manifest = {"name": "project-toolkit", "author": {"name": "someone"}}
    (src / ".claude-plugin" / "plugin.json").write_text(json.dumps(manifest), encoding="utf-8")
    out = tmp_path / "out"
    expect_equal(run_build(src, out), EXIT_OK)
    expect_equal(read_marketplace(out)["owner"], {"name": "someone"})


def test_reinstall_hint_points_to_lean_marketplace(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    src = make_plugin(tmp_path / "src", {"build": SKILL_BODY})
    (src / "hooks").mkdir()
    hint = "Reinstall: /plugin install project-toolkit@ai-agents"
    (src / "hooks" / "hooks.json").write_bytes(f'{{"a": "{hint}", "b": "{hint}"}}\r\n'.encode())
    out = tmp_path / "out"
    expect_equal(run_build(src, out, "--json"), EXIT_OK)
    expect_equal(json.loads(capsys.readouterr().out)["install_hints_rewritten"], HINTS_IN_FIXTURE)
    text = (out / "project-toolkit" / "hooks" / "hooks.json").read_bytes().decode("utf-8")
    expect_equal(text.count("project-toolkit@ai-agents-lean"), HINTS_IN_FIXTURE)
    expect("the line ending changed", ok=text.endswith("\r\n"))
    # A second rewrite does not add another suffix.
    expect_equal(lean.HINT_PATTERN.sub(lean.LEAN_HINT, text), text)


def test_real_plugin_has_no_full_install_hint_in_hooks(tmp_path: Path) -> None:
    out = tmp_path / "out"
    expect_equal(lean.main(["--out", str(out)]), EXIT_OK)
    for rel in lean.HINT_FILES:
        path = out / "project-toolkit" / rel
        expect(rel, ok=not lean.HINT_PATTERN.search(path.read_text(encoding="utf-8")))


@pytest.mark.parametrize("manifest", ["{}", '{"name": ""}', "[]", "not json"])
def test_manifest_without_name_exits_2(tmp_path: Path, manifest: str) -> None:
    src = make_plugin(tmp_path / "src", {"build": SKILL_BODY})
    (src / ".claude-plugin" / "plugin.json").write_text(manifest, encoding="utf-8")
    out = tmp_path / "out"
    expect_equal(run_build(src, out), EXIT_CONFIG)
    expect("--out was created", ok=not out.exists())


def test_plain_text_output_names_install_commands(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    src = make_plugin(tmp_path / "src", {"build": SKILL_BODY})
    out = tmp_path / "out"
    expect_equal(run_build(src, out), EXIT_OK)
    text = capsys.readouterr().out
    expect("the skill count is missing", ok="1 skills set to user-started" in text)
    expect("the add command is missing", ok=f"claude plugin marketplace add {out}" in text)
    expect(
        "the install command is missing",
        ok="claude plugin install project-toolkit@ai-agents-lean" in text,
    )


def test_plain_text_output_quotes_out_path_with_space(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    src = make_plugin(tmp_path / "src", {"build": SKILL_BODY})
    out = tmp_path / "out dir"
    expect_equal(run_build(src, out), EXIT_OK)
    text = capsys.readouterr().out
    expect(
        "the add command does not quote the path",
        ok=f"claude plugin marketplace add {shlex.quote(str(out))}" in text,
    )
    expect("the path is not single-quoted", ok=f"marketplace add '{out}'" in text)
    expect("the path is printed unquoted", ok=f"marketplace add {out}\n" not in text)


def test_copy_failure_exits_1_and_leaves_out_empty(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    src = make_plugin(tmp_path / "src", {"build": SKILL_BODY})
    try:
        (src / "skills" / "build" / "gone").symlink_to(tmp_path / "missing")
    except (OSError, NotImplementedError):
        pytest.skip("this platform cannot create symlinks")
    out = tmp_path / "out"
    expect_equal(run_build(src, out), EXIT_LOGIC)
    expect("the error line is missing", ok="error:" in capsys.readouterr().err)
    expect_equal(list(out.iterdir()), [])


@pytest.mark.parametrize("author", ['"x"', "null", "{}", '{"name": 3}'])
def test_bad_author_falls_back_to_plugin_name(tmp_path: Path, author: str) -> None:
    src = make_plugin(tmp_path / "src", {"build": SKILL_BODY})
    manifest = f'{{"name": "project-toolkit", "author": {author}}}'
    (src / ".claude-plugin" / "plugin.json").write_text(manifest, encoding="utf-8")
    out = tmp_path / "out"
    expect_equal(run_build(src, out), EXIT_OK)
    expect_equal(read_marketplace(out)["owner"], {"name": "project-toolkit"})


@pytest.mark.parametrize("name", [".", "..", "../x", "a/b", "a\\b", "-x", "x\n", "ABS"])
def test_path_shaped_plugin_name_exits_2_and_deletes_nothing(tmp_path: Path, name: str) -> None:
    keep = tmp_path / "keep"
    keep.mkdir()
    (keep / "f").write_text("x", encoding="utf-8")
    plugin_name = str(keep) if name == "ABS" else name
    src = make_plugin(tmp_path / "src", {"bad": "no frontmatter\n"})
    (src / ".claude-plugin" / "plugin.json").write_text(
        json.dumps({"name": plugin_name}), encoding="utf-8"
    )
    out = tmp_path / "out"
    out.mkdir()
    expect_equal(run_build(src, out), EXIT_CONFIG)
    expect_equal((keep / "f").read_text(encoding="utf-8"), "x")
    expect("--out was removed", ok=out.is_dir())
    expect_equal(list(out.iterdir()), [])
    expect("the source manifest is gone", ok=(src / ".claude-plugin" / "plugin.json").is_file())


def test_build_rejects_path_shaped_name_before_writing(tmp_path: Path) -> None:
    src = make_plugin(tmp_path / "src", {"build": SKILL_BODY})
    (src / ".claude-plugin" / "plugin.json").write_text('{"name": ".."}', encoding="utf-8")
    out = tmp_path / "out"
    out.mkdir()
    with pytest.raises(ValueError, match=re.escape("plugin name '..' is not a single folder name")):
        lean.build(src, out)
    expect_equal(list(out.iterdir()), [])
