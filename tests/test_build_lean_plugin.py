"""Tests for scripts/build_lean_plugin.py."""

from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest
import yaml

_SCRIPTS = Path(__file__).resolve().parents[1] / "scripts"
if str(_SCRIPTS) not in sys.path:
    sys.path.insert(0, str(_SCRIPTS))

import build_lean_plugin as lean  # noqa: E402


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


def _frontmatter(text: str) -> dict:
    return yaml.safe_load(text.replace("\r\n", "\n").split("---\n")[1])


# --- set_user_started --------------------------------------------------------


def test_adds_key_at_end_of_frontmatter():
    out = lean.set_user_started("---\nname: a\ndescription: d\n---\n# A\n")
    assert out == "---\nname: a\ndescription: d\ndisable-model-invocation: true\n---\n# A\n"


def test_sets_existing_false_key_to_true():
    out = lean.set_user_started("---\nname: a\ndisable-model-invocation: false\n---\nbody\n")
    assert _frontmatter(out)["disable-model-invocation"] is True
    assert out.count("disable-model-invocation") == 1


def test_keeps_crlf_line_endings():
    out = lean.set_user_started("---\r\nname: a\r\n---\r\nbody\r\n")
    assert out == "---\r\nname: a\r\ndisable-model-invocation: true\r\n---\r\nbody\r\n"


def test_body_dashes_do_not_end_frontmatter_search():
    out = lean.set_user_started("---\nname: a\n---\ntext\n---\nmore\n")
    assert out == "---\nname: a\ndisable-model-invocation: true\n---\ntext\n---\nmore\n"


@pytest.mark.parametrize("text", ["# no frontmatter\n", "---\nname: a\nno close\n", ""])
def test_rejects_missing_frontmatter(text):
    with pytest.raises(lean.FrontmatterError):
        lean.set_user_started(text)


# --- build and main ----------------------------------------------------------


def test_build_writes_marketplace_and_lean_skills(tmp_path):
    src = _plugin(
        tmp_path / "src",
        {"build": "---\nname: build\n---\nB\n", "test": "---\nname: test\n---\nT\n"},
    )
    out = tmp_path / "out"
    assert lean.main(["--source", str(src), "--out", str(out)]) == 0

    market = json.loads((out / ".claude-plugin" / "marketplace.json").read_text(encoding="utf-8"))
    assert market["name"] == "ai-agents-lean"
    assert market["plugins"][0]["name"] == "project-toolkit"
    assert market["plugins"][0]["source"] == "./project-toolkit"

    plugin = out / "project-toolkit"
    for name in ("build", "test"):
        fm = _frontmatter((plugin / "skills" / name / "SKILL.md").read_text(encoding="utf-8"))
        assert fm == {"name": name, "disable-model-invocation": True}
    assert (plugin / "agents" / "analyst.md").read_text(
        encoding="utf-8"
    ) == "---\nname: analyst\n---\nbody\n"
    assert (plugin / ".claude-plugin" / "plugin.json").is_file()
    # Source is not changed.
    assert "disable-model-invocation" not in (src / "skills" / "build" / "SKILL.md").read_text(
        encoding="utf-8"
    )


def test_build_json_summary_and_stable_digest(tmp_path, capsys):
    src = _plugin(tmp_path / "src", {"build": "---\nname: build\n---\nB\n"})
    assert lean.main(["--source", str(src), "--out", str(tmp_path / "o1"), "--json"]) == 0
    first = json.loads(capsys.readouterr().out)
    assert lean.main(["--source", str(src), "--out", str(tmp_path / "o2"), "--json"]) == 0
    second = json.loads(capsys.readouterr().out)
    assert first["skills_user_started"] == 1
    assert len(first["plugin_tree_sha256"]) == 64
    assert first["plugin_tree_sha256"] == second["plugin_tree_sha256"]


def test_digest_changes_with_content(tmp_path):
    a = tmp_path / "a"
    a.mkdir()
    (a / "f").write_text("1", encoding="utf-8")
    before = lean.tree_digest(a)
    (a / "f").write_text("2", encoding="utf-8")
    assert lean.tree_digest(a) != before


def test_bad_skill_exits_1_and_leaves_out_empty(tmp_path, capsys):
    src = _plugin(tmp_path / "src", {"good": "---\nname: good\n---\n", "zbad": "no frontmatter\n"})
    out = tmp_path / "out"
    assert lean.main(["--source", str(src), "--out", str(out)]) == 1
    assert "skills/zbad/SKILL.md" in capsys.readouterr().err
    assert list(out.iterdir()) == []


def test_non_empty_out_exits_2(tmp_path):
    src = _plugin(tmp_path / "src", {"build": "---\nname: build\n---\n"})
    out = tmp_path / "out"
    out.mkdir()
    (out / "keep").write_text("x", encoding="utf-8")
    assert lean.main(["--source", str(src), "--out", str(out)]) == 2
    assert [p.name for p in out.iterdir()] == ["keep"]


def test_missing_plugin_exits_2(tmp_path):
    assert lean.main(["--source", str(tmp_path / "nope"), "--out", str(tmp_path / "out")]) == 2


def test_real_plugin_every_skill_gets_the_key(tmp_path):
    out = tmp_path / "out"
    assert lean.main(["--out", str(out)]) == 0
    skills = sorted((lean.DEFAULT_SOURCE / "skills").glob("*/SKILL.md"))
    assert skills
    for skill_md in skills:
        lean_md = out / "project-toolkit" / "skills" / skill_md.parent.name / "SKILL.md"
        assert _frontmatter(lean_md.read_text(encoding="utf-8"))["disable-model-invocation"] is True


def test_non_utf8_skill_exits_1_and_leaves_out_empty(tmp_path, capsys):
    src = _plugin(tmp_path / "src", {"good": "---\nname: good\n---\n"})
    (src / "skills" / "zbin").mkdir()
    (src / "skills" / "zbin" / "SKILL.md").write_bytes(b"---\nname: \xff\n---\n")
    out = tmp_path / "out"
    assert lean.main(["--source", str(src), "--out", str(out)]) == 1
    assert "skills/zbin/SKILL.md: not UTF-8" in capsys.readouterr().err
    assert list(out.iterdir()) == []
    # A rerun to the same --out is not blocked by a leftover staging folder.
    (src / "skills" / "zbin" / "SKILL.md").write_bytes(b"---\nname: zbin\n---\n")
    assert lean.main(["--source", str(src), "--out", str(out)]) == 0


def test_out_is_a_file_exits_2(tmp_path):
    src = _plugin(tmp_path / "src", {"build": "---\nname: build\n---\n"})
    out = tmp_path / "out"
    out.write_text("x", encoding="utf-8")
    assert lean.main(["--source", str(src), "--out", str(out)]) == 2


def test_digest_ignores_bytecode(tmp_path):
    a = tmp_path / "a"
    (a / "pkg").mkdir(parents=True)
    (a / "pkg" / "m.py").write_text("x = 1\n", encoding="utf-8")
    before = lean.tree_digest(a)
    (a / "pkg" / "__pycache__").mkdir()
    (a / "pkg" / "__pycache__" / "m.cpython-314.pyc").write_bytes(b"\0")
    (a / "pkg" / "n.pyc").write_bytes(b"\0")
    assert lean.tree_digest(a) == before


def test_owner_comes_from_manifest_author(tmp_path):
    src = _plugin(tmp_path / "src", {"build": "---\nname: build\n---\n"})
    manifest = {"name": "project-toolkit", "author": {"name": "someone"}}
    (src / ".claude-plugin" / "plugin.json").write_text(json.dumps(manifest), encoding="utf-8")
    out = tmp_path / "out"
    assert lean.main(["--source", str(src), "--out", str(out)]) == 0
    market = json.loads((out / ".claude-plugin" / "marketplace.json").read_text(encoding="utf-8"))
    assert market["owner"] == {"name": "someone"}


def test_reinstall_hint_points_to_lean_marketplace(tmp_path, capsys):
    src = _plugin(tmp_path / "src", {"build": "---\nname: build\n---\n"})
    (src / "hooks").mkdir()
    hint = "Reinstall: /plugin install project-toolkit@ai-agents"
    (src / "hooks" / "hooks.json").write_bytes(f'{{"a": "{hint}", "b": "{hint}"}}\r\n'.encode())
    out = tmp_path / "out"
    assert lean.main(["--source", str(src), "--out", str(out), "--json"]) == 0
    assert json.loads(capsys.readouterr().out)["install_hints_rewritten"] == 2
    text = (out / "project-toolkit" / "hooks" / "hooks.json").read_bytes().decode("utf-8")
    assert text.count("project-toolkit@ai-agents-lean") == 2
    assert text.endswith("\r\n")
    # A second rewrite does not add another suffix.
    assert lean._HINT.sub(lean._LEAN_HINT, text) == text


def test_real_plugin_has_no_full_install_hint_in_hooks(tmp_path):
    out = tmp_path / "out"
    assert lean.main(["--out", str(out)]) == 0
    for rel in lean._HINT_FILES:
        path = out / "project-toolkit" / rel
        assert not lean._HINT.search(path.read_text(encoding="utf-8")), rel


def test_existing_true_key_stays_one_line():
    text = "---\nname: a\ndisable-model-invocation: true\n---\nbody\n"
    assert lean.set_user_started(text) == text


@pytest.mark.parametrize("manifest", ["{}", '{"name": ""}', "[]", "not json"])
def test_manifest_without_name_exits_2(tmp_path, manifest):
    src = _plugin(tmp_path / "src", {"build": "---\nname: build\n---\n"})
    (src / ".claude-plugin" / "plugin.json").write_text(manifest, encoding="utf-8")
    out = tmp_path / "out"
    assert lean.main(["--source", str(src), "--out", str(out)]) == 2
    assert not out.exists()


def test_plain_text_output_names_install_commands(tmp_path, capsys):
    src = _plugin(tmp_path / "src", {"build": "---\nname: build\n---\n"})
    out = tmp_path / "out"
    assert lean.main(["--source", str(src), "--out", str(out)]) == 0
    text = capsys.readouterr().out
    assert "1 skills set to user-started" in text
    assert f"claude plugin marketplace add {out}" in text
    assert "claude plugin install project-toolkit@ai-agents-lean" in text


def test_copy_failure_exits_1_and_leaves_out_empty(tmp_path, capsys):
    src = _plugin(tmp_path / "src", {"build": "---\nname: build\n---\n"})
    try:
        (src / "skills" / "build" / "gone").symlink_to(tmp_path / "missing")
    except OSError:
        pytest.skip("this platform cannot create symlinks")
    out = tmp_path / "out"
    assert lean.main(["--source", str(src), "--out", str(out)]) == 1
    assert "error:" in capsys.readouterr().err
    assert list(out.iterdir()) == []


@pytest.mark.parametrize("author", ['"x"', "null", "{}", '{"name": 3}'])
def test_bad_author_falls_back_to_plugin_name(tmp_path, author):
    src = _plugin(tmp_path / "src", {"build": "---\nname: build\n---\n"})
    manifest = f'{{"name": "project-toolkit", "author": {author}}}'
    (src / ".claude-plugin" / "plugin.json").write_text(manifest, encoding="utf-8")
    out = tmp_path / "out"
    assert lean.main(["--source", str(src), "--out", str(out)]) == 0
    market = json.loads((out / ".claude-plugin" / "marketplace.json").read_text(encoding="utf-8"))
    assert market["owner"] == {"name": "project-toolkit"}


@pytest.mark.parametrize("name", [".", "..", "../x", "a/b", "a\\b", "-x", "x\n", "ABS"])
def test_path_shaped_plugin_name_exits_2_and_deletes_nothing(tmp_path, name):
    keep = tmp_path / "keep"
    keep.mkdir()
    (keep / "f").write_text("x", encoding="utf-8")
    if name == "ABS":
        name = str(keep)
    src = _plugin(tmp_path / "src", {"bad": "no frontmatter\n"})
    (src / ".claude-plugin" / "plugin.json").write_text(
        json.dumps({"name": name}), encoding="utf-8"
    )
    out = tmp_path / "out"
    out.mkdir()
    assert lean.main(["--source", str(src), "--out", str(out)]) == 2
    assert (keep / "f").read_text(encoding="utf-8") == "x"
    assert out.is_dir() and list(out.iterdir()) == []
    assert (src / ".claude-plugin" / "plugin.json").is_file()


def test_build_rejects_path_shaped_name_before_writing(tmp_path):
    src = _plugin(tmp_path / "src", {"build": "---\nname: build\n---\n"})
    (src / ".claude-plugin" / "plugin.json").write_text('{"name": ".."}', encoding="utf-8")
    out = tmp_path / "out"
    out.mkdir()
    with pytest.raises(ValueError):
        lean.build(src, out)
    assert list(out.iterdir()) == []
