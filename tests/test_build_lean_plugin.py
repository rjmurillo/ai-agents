"""Tests for scripts/build_lean_plugin.py."""

from __future__ import annotations

import json
import re
import shlex
import shutil
from typing import TYPE_CHECKING, TypeVar

import pytest
import yaml

from scripts import build_lean_plugin as lean

if TYPE_CHECKING:
    from pathlib import Path

EXIT_OK = 0
EXIT_LOGIC = 1
EXIT_CONFIG = 2
DIGEST_HEX_LENGTH = 64
HINTS_IN_FIXTURE = 2
KEY = "disable-model-invocation"
KEY_ON = True
SKILL_BODY = "---\nname: build\n---\n"
_T = TypeVar("_T")


def _expect(message: str, *, ok: bool) -> None:
    if not ok:
        pytest.fail(message)


def _expect_equal(actual: _T, expected: _T) -> None:
    if actual != expected:
        pytest.fail(f"expected {expected!r}, got {actual!r}")


def _plugin(root: Path, skills: dict[str, str]) -> Path:
    (root / ".claude-plugin").mkdir(parents=True)
    (root / ".claude-plugin" / "plugin.json").write_text(
        json.dumps({"name": "project-toolkit"}), encoding="utf-8"
    )
    (root / "agents").mkdir()
    (root / "agents" / "analyst.md").write_text("---\nname: analyst\n---\nbody\n", encoding="utf-8")
    for name, text in skills.items():
        (root / "skills" / name).mkdir(parents=True)
        (root / "skills" / name / "SKILL.md").write_bytes(text.encode("utf-8"))
    return root


def _frontmatter(text: str) -> dict[str, lean.JsonValue]:
    return yaml.safe_load(text.replace("\r\n", "\n").split("---\n")[1])


def _run(src: Path, out: Path, *extra: str) -> int:
    return lean.main(["--source", str(src), "--out", str(out), *extra])


def _read_marketplace(out: Path) -> dict[str, lean.JsonValue]:
    path = out / ".claude-plugin" / "marketplace.json"
    return json.loads(path.read_text(encoding="utf-8"))


# --- set_user_started --------------------------------------------------------


def test_adds_key_at_end_of_frontmatter() -> None:
    out = lean.set_user_started("---\nname: a\ndescription: d\n---\n# A\n")
    _expect_equal(out, "---\nname: a\ndescription: d\ndisable-model-invocation: true\n---\n# A\n")


def test_sets_existing_false_key_to_true() -> None:
    out = lean.set_user_started("---\nname: a\ndisable-model-invocation: false\n---\nbody\n")
    _expect_equal(_frontmatter(out)[KEY], KEY_ON)
    _expect_equal(out.count(KEY), 1)


def test_keeps_crlf_line_endings() -> None:
    out = lean.set_user_started("---\r\nname: a\r\n---\r\nbody\r\n")
    _expect_equal(out, "---\r\nname: a\r\ndisable-model-invocation: true\r\n---\r\nbody\r\n")


def test_line_ending_comes_from_opening_line() -> None:
    out = lean.set_user_started("---\nname: a\n---\nbody\r\n")
    _expect_equal(out, "---\nname: a\ndisable-model-invocation: true\n---\nbody\r\n")


def test_keeps_indent_of_indented_mapping() -> None:
    text = "---\n  name: a\n  disable-model-invocation: false\n---\nbody\n"
    out = lean.set_user_started(text)
    _expect_equal(out, "---\n  name: a\n  disable-model-invocation: true\n---\nbody\n")
    _expect_equal(_frontmatter(out)[KEY], KEY_ON)


def test_inserts_key_at_mapping_indent() -> None:
    out = lean.set_user_started("---\n  name: a\n---\nbody\n")
    _expect_equal(out, "---\n  name: a\n  disable-model-invocation: true\n---\nbody\n")


def test_indented_comment_does_not_set_the_indent() -> None:
    text = "---\n  # c\nname: a\ndisable-model-invocation: false\n---\n"
    out = lean.set_user_started(text)
    _expect_equal(out, "---\n  # c\nname: a\ndisable-model-invocation: true\n---\n")
    _expect_equal(_frontmatter(out)[KEY], KEY_ON)


def test_nested_key_is_not_the_top_level_key() -> None:
    text = "---\nname: a\nmeta:\n  disable-model-invocation: false\n---\n"
    out = lean.set_user_started(text)
    _expect_equal(out.count(KEY), 2)
    _expect_equal(_frontmatter(out)[KEY], KEY_ON)


def test_body_dashes_do_not_end_frontmatter_search() -> None:
    out = lean.set_user_started("---\nname: a\n---\ntext\n---\nmore\n")
    _expect_equal(out, "---\nname: a\ndisable-model-invocation: true\n---\ntext\n---\nmore\n")


@pytest.mark.parametrize(
    ("text", "reason"),
    [
        ("# no frontmatter\n", "no opening '---' line"),
        ("---\nname: a\nno close\n", "no closing '---' line"),
        ("", "no opening '---' line"),
        (
            "---\ndisable-model-invocation:\n  false\n---\n",
            "would change or break other frontmatter values",
        ),
        (
            "---\ndisable-model-invocation: >\n  false\n---\n",
            "would change or break other frontmatter values",
        ),
        (
            "---\ndisable-model-invocation: >-\n  x\n---\n",
            "would change or break other frontmatter values",
        ),
        (
            "---\ndisable-model-invocation: |2\n  x\n---\n",
            "would change or break other frontmatter values",
        ),
        (
            "---\ndisable-model-invocation: # c\n  false\n---\n",
            "would change or break other frontmatter values",
        ),
        (
            "---\ndisable-model-invocation: !!bool\n  false\n---\n",
            "would change or break other frontmatter values",
        ),
        (
            "---\ndisable-model-invocation: fal\n  se\n---\n",
            "would change or break other frontmatter values",
        ),
        (
            "---\r\ndisable-model-invocation:\r\n  false\r\n---\r\n",
            "would change or break other frontmatter values",
        ),
    ],
)
def test_rejects_missing_frontmatter(text: str, reason: str) -> None:
    with pytest.raises(lean.FrontmatterError, match=re.escape(reason)):
        lean.set_user_started(text)


def test_null_key_before_a_sibling_is_set_to_true() -> None:
    out = lean.set_user_started("---\ndisable-model-invocation:\nname: a\n---\n")
    _expect_equal(out, "---\ndisable-model-invocation: true\nname: a\n---\n")


def test_continued_value_exits_1_and_leaves_out_empty(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    text = "---\nname: a\ndisable-model-invocation:\n  false\n---\n"
    src = _plugin(tmp_path / "src", {"a": text})
    out = tmp_path / "out"
    _expect_equal(_run(src, out), EXIT_LOGIC)
    _expect("the error does not give the reason", ok="would change" in capsys.readouterr().err)
    _expect_equal(list(out.iterdir()), [])


def test_inline_value_then_indented_comment_is_set() -> None:
    text = "---\ndisable-model-invocation: false\n  # note\nname: a\n---\n"
    out = lean.set_user_started(text)
    _expect_equal(out, "---\ndisable-model-invocation: true\n  # note\nname: a\n---\n")


def test_null_key_then_indented_comment_then_sibling_is_set() -> None:
    out = lean.set_user_started("---\ndisable-model-invocation:\n  # note\nname: a\n---\n")
    _expect_equal(_frontmatter(out), {KEY: KEY_ON, "name": "a"})


def test_unclosed_flow_value_is_refused() -> None:
    with pytest.raises(lean.FrontmatterError, match="would change or break"):
        lean.set_user_started("---\ndisable-model-invocation: [\nfalse]\n---\n")


def test_frontmatter_that_is_not_a_mapping_is_refused() -> None:
    with pytest.raises(lean.FrontmatterError, match="not a valid YAML mapping"):
        lean.set_user_started("---\n- a\n- b\n---\n")


def test_existing_true_key_stays_one_line() -> None:
    text = "---\nname: a\ndisable-model-invocation: true\n---\nbody\n"
    _expect_equal(lean.set_user_started(text), text)


# --- build and main ----------------------------------------------------------


def test_build_writes_marketplace_and_lean_skills(tmp_path: Path) -> None:
    src = _plugin(
        tmp_path / "src",
        {"build": "---\nname: build\n---\nB\n", "test": "---\nname: test\n---\nT\n"},
    )
    out = tmp_path / "out"
    _expect_equal(_run(src, out), EXIT_OK)

    market = _read_marketplace(out)
    _expect_equal(market["name"], "ai-agents-lean")
    plugins = market["plugins"]
    if not isinstance(plugins, list) or not plugins or not isinstance(plugins[0], dict):
        pytest.fail(f"marketplace plugins is not a list of objects: {plugins!r}")
    _expect_equal(plugins[0]["name"], "project-toolkit")
    _expect_equal(plugins[0]["source"], "./project-toolkit")

    plugin = out / "project-toolkit"
    for name in ("build", "test"):
        fm = _frontmatter((plugin / "skills" / name / "SKILL.md").read_text(encoding="utf-8"))
        _expect_equal(fm, {"name": name, KEY: True})
    analyst = (plugin / "agents" / "analyst.md").read_text(encoding="utf-8")
    _expect_equal(analyst, "---\nname: analyst\n---\nbody\n")
    _expect("plugin.json was not copied", ok=(plugin / ".claude-plugin" / "plugin.json").is_file())
    # Source is not changed.
    source_skill = (src / "skills" / "build" / "SKILL.md").read_text(encoding="utf-8")
    _expect("the source SKILL.md was changed", ok=KEY not in source_skill)


def test_build_json_summary_and_stable_digest(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    src = _plugin(tmp_path / "src", {"build": SKILL_BODY})
    _expect_equal(_run(src, tmp_path / "o1", "--json"), EXIT_OK)
    first = json.loads(capsys.readouterr().out)
    _expect_equal(_run(src, tmp_path / "o2", "--json"), EXIT_OK)
    second = json.loads(capsys.readouterr().out)
    _expect_equal(first["skills_user_started"], 1)
    _expect_equal(len(first["plugin_tree_sha256"]), DIGEST_HEX_LENGTH)
    _expect_equal(first["plugin_tree_sha256"], second["plugin_tree_sha256"])


def test_json_summary_keys(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    src = _plugin(tmp_path / "src", {"build": SKILL_BODY})
    _expect_equal(_run(src, tmp_path / "out", "--json"), EXIT_OK)
    summary = json.loads(capsys.readouterr().out)
    _expect_equal(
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
    before = lean.tree_digest(a)
    (a / "f").write_text("2", encoding="utf-8")
    _expect("the digest did not change with the content", ok=lean.tree_digest(a) != before)


def test_bad_skill_exits_1_and_leaves_out_empty(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    src = _plugin(tmp_path / "src", {"good": "---\nname: good\n---\n", "zbad": "no frontmatter\n"})
    out = tmp_path / "out"
    _expect_equal(_run(src, out), EXIT_LOGIC)
    _expect(
        "the error does not name the file", ok="skills/zbad/SKILL.md" in capsys.readouterr().err
    )
    _expect_equal(list(out.iterdir()), [])


def test_non_empty_out_exits_2(tmp_path: Path) -> None:
    src = _plugin(tmp_path / "src", {"build": SKILL_BODY})
    out = tmp_path / "out"
    out.mkdir()
    (out / "keep").write_text("x", encoding="utf-8")
    _expect_equal(_run(src, out), EXIT_CONFIG)
    _expect_equal([p.name for p in out.iterdir()], ["keep"])


def test_out_inside_source_exits_2(tmp_path: Path) -> None:
    src = _plugin(tmp_path / "src", {"build": SKILL_BODY})
    _expect_equal(_run(src, src / "lean-output"), EXIT_CONFIG)
    _expect("the output folder was made inside the source", ok=not (src / "lean-output").exists())


def test_digest_failure_exits_1_and_leaves_out_empty(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    src = _plugin(tmp_path / "src", {"build": SKILL_BODY})
    out = tmp_path / "out"

    def _fail(_root: Path) -> str:
        raise PermissionError(str(_root))

    monkeypatch.setattr(lean, "tree_digest", _fail)
    _expect_equal(_run(src, out), EXIT_LOGIC)
    _expect_equal(list(out.iterdir()), [])


def test_unreadable_manifest_exits_2(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    src = _plugin(tmp_path / "src", {"build": SKILL_BODY})
    out = tmp_path / "out"

    def _fail(_source: Path) -> str:
        raise PermissionError(str(_source))

    monkeypatch.setattr(lean, "_check_source", _fail)
    _expect_equal(_run(src, out), EXIT_CONFIG)
    _expect("no error line was printed", ok="error:" in capsys.readouterr().err)
    _expect("--out was made after a read error", ok=not out.exists())


def test_out_mkdir_failure_exits_1(tmp_path: Path) -> None:
    src = _plugin(tmp_path / "src", {"build": SKILL_BODY})
    blocker = tmp_path / "file"
    blocker.write_text("x", encoding="utf-8")
    _expect_equal(_run(src, blocker / "out"), EXIT_LOGIC)


def test_build_keeps_existing_output_it_did_not_write(tmp_path: Path) -> None:
    src = _plugin(tmp_path / "src", {"build": SKILL_BODY})
    out = tmp_path / "out"
    (out / "project-toolkit").mkdir(parents=True)
    (out / ".claude-plugin").mkdir()
    (out / ".claude-plugin" / "keep").write_text("x", encoding="utf-8")
    with pytest.raises(FileExistsError, match=re.escape("nothing was written")):
        lean.build(src, out)
    _expect("an existing folder was removed", ok=(out / ".claude-plugin" / "keep").is_file())
    _expect("an existing folder was removed", ok=(out / "project-toolkit").is_dir())


def test_cleanup_keeps_a_folder_another_build_made(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    src = _plugin(tmp_path / "src", {"build": SKILL_BODY})
    out = tmp_path / "out"
    other = out / ".claude-plugin" / "other"

    def _race(*_args: str, **_kwargs: str) -> None:
        other.parent.mkdir()
        other.write_text("x", encoding="utf-8")
        raise PermissionError(str(other))

    monkeypatch.setattr(shutil, "copytree", _race)
    with pytest.raises(PermissionError, match=re.escape(str(other))):
        lean.build(src, out)
    _expect("another build's folder was removed", ok=other.is_file())
    _expect("the staging folder was left", ok=not (out / ".project-toolkit.partial").exists())


def test_missing_plugin_exits_2(tmp_path: Path) -> None:
    _expect_equal(_run(tmp_path / "nope", tmp_path / "out"), EXIT_CONFIG)


def test_real_plugin_every_skill_gets_the_key(tmp_path: Path) -> None:
    out = tmp_path / "out"
    _expect_equal(lean.main(["--out", str(out)]), EXIT_OK)
    skills = sorted((lean.DEFAULT_SOURCE / "skills").glob("*/SKILL.md"))
    _expect("the real plugin has no skills", ok=bool(skills))
    for skill_md in skills:
        lean_md = out / "project-toolkit" / "skills" / skill_md.parent.name / "SKILL.md"
        _expect_equal(_frontmatter(lean_md.read_text(encoding="utf-8"))[KEY], KEY_ON)


def test_non_utf8_skill_exits_1_and_leaves_out_empty(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    src = _plugin(tmp_path / "src", {"good": "---\nname: good\n---\n"})
    (src / "skills" / "zbin").mkdir()
    (src / "skills" / "zbin" / "SKILL.md").write_bytes(b"---\nname: \xff\n---\n")
    out = tmp_path / "out"
    _expect_equal(_run(src, out), EXIT_LOGIC)
    _expect(
        "the error does not name the file",
        ok="skills/zbin/SKILL.md: not UTF-8" in capsys.readouterr().err,
    )
    _expect_equal(list(out.iterdir()), [])
    # A rerun to the same --out is not blocked by a leftover staging folder.
    (src / "skills" / "zbin" / "SKILL.md").write_bytes(b"---\nname: zbin\n---\n")
    _expect_equal(_run(src, out), EXIT_OK)


def test_non_utf8_hook_file_exits_1_and_leaves_out_empty(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    src = _plugin(tmp_path / "src", {"build": SKILL_BODY})
    (src / "hooks").mkdir()
    (src / "hooks" / "hooks.json").write_bytes(b'{"a": "\xff"}')
    out = tmp_path / "out"
    _expect_equal(_run(src, out), EXIT_LOGIC)
    _expect(
        "the error does not name the hook file",
        ok="hooks/hooks.json: not UTF-8" in capsys.readouterr().err,
    )
    _expect_equal(list(out.iterdir()), [])


def test_out_is_a_file_exits_2(tmp_path: Path) -> None:
    src = _plugin(tmp_path / "src", {"build": SKILL_BODY})
    out = tmp_path / "out"
    out.write_text("x", encoding="utf-8")
    _expect_equal(_run(src, out), EXIT_CONFIG)


def test_digest_ignores_bytecode(tmp_path: Path) -> None:
    a = tmp_path / "a"
    (a / "pkg").mkdir(parents=True)
    (a / "pkg" / "m.py").write_text("x = 1\n", encoding="utf-8")
    before = lean.tree_digest(a)
    (a / "pkg" / "__pycache__").mkdir()
    (a / "pkg" / "__pycache__" / "m.cpython-314.pyc").write_bytes(b"\0")
    (a / "pkg" / "n.pyc").write_bytes(b"\0")
    _expect_equal(lean.tree_digest(a), before)


def test_owner_comes_from_manifest_author(tmp_path: Path) -> None:
    src = _plugin(tmp_path / "src", {"build": SKILL_BODY})
    manifest = {"name": "project-toolkit", "author": {"name": "someone"}}
    (src / ".claude-plugin" / "plugin.json").write_text(json.dumps(manifest), encoding="utf-8")
    out = tmp_path / "out"
    _expect_equal(_run(src, out), EXIT_OK)
    _expect_equal(_read_marketplace(out)["owner"], {"name": "someone"})


def test_reinstall_hint_points_to_lean_marketplace(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    src = _plugin(tmp_path / "src", {"build": SKILL_BODY})
    (src / "hooks").mkdir()
    hint = "Reinstall: /plugin install project-toolkit@ai-agents"
    (src / "hooks" / "hooks.json").write_bytes(f'{{"a": "{hint}", "b": "{hint}"}}\r\n'.encode())
    out = tmp_path / "out"
    _expect_equal(_run(src, out, "--json"), EXIT_OK)
    _expect_equal(json.loads(capsys.readouterr().out)["install_hints_rewritten"], HINTS_IN_FIXTURE)
    text = (out / "project-toolkit" / "hooks" / "hooks.json").read_bytes().decode("utf-8")
    _expect_equal(text.count("project-toolkit@ai-agents-lean"), HINTS_IN_FIXTURE)
    _expect("the line ending changed", ok=text.endswith("\r\n"))
    # A second rewrite does not add another suffix.
    _expect_equal(lean.HINT_PATTERN.sub(lean.LEAN_HINT, text), text)


def test_real_plugin_has_no_full_install_hint_in_hooks(tmp_path: Path) -> None:
    out = tmp_path / "out"
    _expect_equal(lean.main(["--out", str(out)]), EXIT_OK)
    for rel in lean.HINT_FILES:
        path = out / "project-toolkit" / rel
        _expect(rel, ok=not lean.HINT_PATTERN.search(path.read_text(encoding="utf-8")))


@pytest.mark.parametrize("manifest", ["{}", '{"name": ""}', "[]", "not json"])
def test_manifest_without_name_exits_2(tmp_path: Path, manifest: str) -> None:
    src = _plugin(tmp_path / "src", {"build": SKILL_BODY})
    (src / ".claude-plugin" / "plugin.json").write_text(manifest, encoding="utf-8")
    out = tmp_path / "out"
    _expect_equal(_run(src, out), EXIT_CONFIG)
    _expect("--out was created", ok=not out.exists())


def test_plain_text_output_names_install_commands(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    src = _plugin(tmp_path / "src", {"build": SKILL_BODY})
    out = tmp_path / "out"
    _expect_equal(_run(src, out), EXIT_OK)
    text = capsys.readouterr().out
    _expect("the skill count is missing", ok="1 skills set to user-started" in text)
    _expect("the add command is missing", ok=f"claude plugin marketplace add {out}" in text)
    _expect(
        "the install command is missing",
        ok="claude plugin install project-toolkit@ai-agents-lean" in text,
    )


def test_plain_text_output_quotes_out_path_with_space(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    src = _plugin(tmp_path / "src", {"build": SKILL_BODY})
    out = tmp_path / "out dir"
    _expect_equal(_run(src, out), EXIT_OK)
    text = capsys.readouterr().out
    _expect(
        "the add command does not quote the path",
        ok=f"claude plugin marketplace add {shlex.quote(str(out))}" in text,
    )
    _expect("the path is not single-quoted", ok=f"marketplace add '{out}'" in text)
    _expect("the path is printed unquoted", ok=f"marketplace add {out}\n" not in text)


def test_copy_failure_exits_1_and_leaves_out_empty(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    src = _plugin(tmp_path / "src", {"build": SKILL_BODY})
    try:
        (src / "skills" / "build" / "gone").symlink_to(tmp_path / "missing")
    except (OSError, NotImplementedError):
        pytest.skip("this platform cannot create symlinks")
    out = tmp_path / "out"
    _expect_equal(_run(src, out), EXIT_LOGIC)
    _expect("the error line is missing", ok="error:" in capsys.readouterr().err)
    _expect_equal(list(out.iterdir()), [])


@pytest.mark.parametrize("author", ['"x"', "null", "{}", '{"name": 3}'])
def test_bad_author_falls_back_to_plugin_name(tmp_path: Path, author: str) -> None:
    src = _plugin(tmp_path / "src", {"build": SKILL_BODY})
    manifest = f'{{"name": "project-toolkit", "author": {author}}}'
    (src / ".claude-plugin" / "plugin.json").write_text(manifest, encoding="utf-8")
    out = tmp_path / "out"
    _expect_equal(_run(src, out), EXIT_OK)
    _expect_equal(_read_marketplace(out)["owner"], {"name": "project-toolkit"})


@pytest.mark.parametrize("name", [".", "..", "../x", "a/b", "a\\b", "-x", "x\n", "ABS"])
def test_path_shaped_plugin_name_exits_2_and_deletes_nothing(tmp_path: Path, name: str) -> None:
    keep = tmp_path / "keep"
    keep.mkdir()
    (keep / "f").write_text("x", encoding="utf-8")
    plugin_name = str(keep) if name == "ABS" else name
    src = _plugin(tmp_path / "src", {"bad": "no frontmatter\n"})
    (src / ".claude-plugin" / "plugin.json").write_text(
        json.dumps({"name": plugin_name}), encoding="utf-8"
    )
    out = tmp_path / "out"
    out.mkdir()
    _expect_equal(_run(src, out), EXIT_CONFIG)
    _expect_equal((keep / "f").read_text(encoding="utf-8"), "x")
    _expect("--out was removed", ok=out.is_dir())
    _expect_equal(list(out.iterdir()), [])
    _expect("the source manifest is gone", ok=(src / ".claude-plugin" / "plugin.json").is_file())


def test_build_rejects_path_shaped_name_before_writing(tmp_path: Path) -> None:
    src = _plugin(tmp_path / "src", {"build": SKILL_BODY})
    (src / ".claude-plugin" / "plugin.json").write_text('{"name": ".."}', encoding="utf-8")
    out = tmp_path / "out"
    out.mkdir()
    with pytest.raises(ValueError, match=re.escape("plugin name '..' is not a single folder name")):
        lean.build(src, out)
    _expect_equal(list(out.iterdir()), [])
