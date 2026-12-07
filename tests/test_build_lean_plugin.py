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
