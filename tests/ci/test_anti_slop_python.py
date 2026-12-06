"""Exercise the published Python anti-slop catalog and its blocking adapter."""

import os
import sys
from pathlib import Path
from subprocess import run

import pytest

from scripts.ci import anti_slop_python
from scripts.ci.count_ratchet import git_environment


def _git(root: Path, *args: str) -> None:
    run(["git", *args], cwd=root, env=git_environment(), check=True, capture_output=True)


def test_real_scan_counts_rules_and_only_tracked_files(tmp_path: Path) -> None:
    _git(tmp_path, "init", "-q")
    source = """\
def lookup(data: dict[str, str]):
    return data.get('key', None)

def choose(a, b):
    if bool(a):
        return b
    return None
"""
    (tmp_path / "source.py").write_text(source, encoding="utf-8")
    (tmp_path / "scratch.py").write_text(source, encoding="utf-8")
    (tmp_path / "empty.py").write_text("", encoding="utf-8")
    _git(tmp_path, "add", "source.py", "empty.py")

    counts = anti_slop_python.scan(tmp_path)

    assert counts["py:ruff:SIM910"] == 1
    assert counts["py:scb:pointless-bool-cast"] == 1
    assert counts["py:scb:duplicated-if-condition"] == 0
    assert counts["py:ruff:C901"] == 0


def test_index_symlink_is_excluded_in_text_link_checkout(tmp_path: Path) -> None:
    _git(tmp_path, "init", "-q")
    _git(tmp_path, "config", "core.symlinks", "false")
    (tmp_path / "link.py").write_text("target.py", encoding="utf-8")
    blob = run(
        ["git", "hash-object", "-w", "link.py"],
        cwd=tmp_path,
        env=git_environment(),
        check=True,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
    ).stdout.strip()
    _git(tmp_path, "update-index", "--add", "--cacheinfo", f"120000,{blob},link.py")

    assert anti_slop_python._paths(tmp_path, None) == []


def test_upstream_complexity_rule(tmp_path: Path) -> None:
    source = "def extreme(value):\n"
    source += "".join(
        f"    if value == {number}:\n        return {number}\n" for number in range(31)
    )
    source += "    return None\n"
    (tmp_path / "one.py").write_text(source, encoding="utf-8")

    counts = anti_slop_python.scan(tmp_path, ["one.py"])

    assert counts["py:ruff:C901"] == 1


def test_empty_scope_includes_complete_pinned_catalog(tmp_path: Path) -> None:
    counts = anti_slop_python.scan(tmp_path, [])
    assert sum(key.startswith("py:scb:") for key in counts) == 197
    assert sum(key.startswith("py:ruff:") for key in counts) == 832
    assert set(counts.values()) == {0}


def test_unreadable_input_is_not_a_zero_count(tmp_path: Path) -> None:
    with pytest.raises(anti_slop_python.ScanError, match="cannot be read"):
        anti_slop_python.scan(tmp_path, ["missing.py"])


def test_scanner_failure_is_not_a_zero_count(tmp_path: Path) -> None:
    with pytest.raises(anti_slop_python.ScanError, match="adapter failed"):
        anti_slop_python._scb_counts(tmp_path, ["missing.py"])


def test_upstream_any_rule_includes_dynamic_mapping_annotations(tmp_path: Path) -> None:
    source = """\
from typing import Any, Mapping

def visit(payload: dict[str, Any], data: Mapping[str, Any], values: list[Any]) -> None:
    pass
"""
    (tmp_path / "one.py").write_text(source, encoding="utf-8")
    counts = anti_slop_python.scan(tmp_path, ["one.py"])
    assert counts["py:scb:generic-with-any"] == 3


def test_json_lines_accept_unicode_separators_inside_findings(tmp_path: Path) -> None:
    source = 'if bool("a\u2028b\u2029c"):\n    assert False\n'
    (tmp_path / "one.py").write_text(source, encoding="utf-8")

    counts = anti_slop_python.scan(tmp_path, ["one.py"])

    assert counts["py:ruff:S101"] == 1
    assert counts["py:scb:pointless-bool-cast"] == 1


def test_ruff_inline_suppressions_do_not_lower_counts(tmp_path: Path) -> None:
    (tmp_path / "one.py").write_text(
        "def configure(enabled: bool):  # noqa: FBT001\n    return enabled\n", encoding="utf-8"
    )

    assert anti_slop_python.scan(tmp_path, ["one.py"])["py:ruff:FBT001"] == 1


def test_ast_grep_inline_directives_rejected(tmp_path: Path) -> None:
    directive = "# ast-grep-ignore\n"
    (tmp_path / "one.py").write_text(directive + "value = 1\n", encoding="utf-8")

    with pytest.raises(anti_slop_python.ScanError, match="Inline ast-grep ignore directive"):
        anti_slop_python.scan(tmp_path, ["one.py"])


@pytest.mark.skipif(sys.platform == "win32", reason="the stand-in uv is a shebang script")
def test_scb_venv_is_created_outside_the_checkout(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The scb-check venv must not land under scripts/, where walkers read it."""
    fake_bin = tmp_path / "bin"
    fake_bin.mkdir()
    record = tmp_path / "uv-env.txt"
    fake_uv = fake_bin / "uv"
    fake_uv.write_text(
        "#!/usr/bin/env python3\n"
        "import os, pathlib\n"
        "venv = os.environ.get('UV_PROJECT_ENVIRONMENT', '')\n"
        f"pathlib.Path({record.as_posix()!r}).write_text(venv)\n"
        "print('{\"rule\": 0}')\n",
        encoding="utf-8",
    )
    fake_uv.chmod(0o755)
    monkeypatch.setenv("PATH", f"{fake_bin}{os.pathsep}{os.environ['PATH']}")
    monkeypatch.delenv("UV_PROJECT_ENVIRONMENT", raising=False)
    monkeypatch.setenv("XDG_CACHE_HOME", str(tmp_path / "cache"))

    anti_slop_python.scan(tmp_path, [])

    used = record.read_text(encoding="utf-8")
    prefix = str(tmp_path / "cache" / "ai-agents" / "anti-slop-rules-venv-")
    if not used.startswith(prefix):
        pytest.fail(f"uv must run with a venv under {prefix}*, got {used!r}")


def test_scb_venv_ignores_a_relative_cache_home(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("XDG_CACHE_HOME", ".cache")
    venv = anti_slop_python.scb_environment_path()
    if not venv.is_absolute() or anti_slop_python.SCB_PROJECT in venv.parents:
        pytest.fail(f"a relative XDG_CACHE_HOME must not place the venv at {venv}")
