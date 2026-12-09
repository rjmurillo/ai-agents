"""Contract tests for the security-scan, threat-modeling, and codeql-scan fold.

The three skills folded into `security-review` (ADR-131 Amendment 2026-12-08).
Their procedures live in `references/security-scan.md`,
`references/threat-modeling.md`, and `references/codeql-scan.md`. The CWE-78
scanner and the STRIDE scripts live in `scripts/`, the CodeQL wrapper in
`scripts/codeql/`, and the STRIDE template in `templates/`. These tests pin what
a later edit can break without another gate noticing: the folded triggers in
the `security-review` description, the moved files in every rendered tree, the
mode table, the CodeQL guard scope, and the retired skill trees.
"""

from __future__ import annotations

import importlib.util
import subprocess
import sys
from pathlib import Path
from typing import Any

import pytest

from tests.require_support import require
from tests.skills.fold_contract_support import frontmatter_description, read_text

# Any value a test checks.
_Value = Any


def _verify(condition: _Value, message: str = "requirement failed") -> None:
    """Fail the test with message unless condition is truthy.

    Args:
        condition: The value that must be truthy.
        message: The failure text.
    """
    require(condition, message)


_ROOT = Path(__file__).resolve().parents[3]
_DESCRIPTION_CAP = 200
_TEMPLATE = _ROOT / "templates" / "skills" / "security-review.SKILL.md.tmpl"
_RETIRED = ("security-scan", "threat-modeling", "codeql-scan")
_SKILL_DIR = _ROOT / "src" / "claude" / "skills" / "security-review"
_RENDERED_ROOTS = [
    _ROOT / ".claude" / "skills",
    _ROOT / "src" / "claude" / "skills",
    _ROOT / "src" / "codex" / "skills",
    _ROOT / "src" / "copilot-cli" / "skills",
    _ROOT / "src" / "cursor" / "skills",
    _ROOT / "src" / "muse" / "skills",
]
_HERMES_ROOT = _ROOT / "src" / "hermes" / "project-toolkit-quality" / "skills"
_RETIRED_ROOTS = [*_RENDERED_ROOTS, _HERMES_ROOT, _ROOT / ".agents" / "skills"]
_SCANNER_FILES = (
    "references/security-scan.md",
    "references/vulnerability-patterns.md",
    "scripts/scan_vulnerabilities.py",
    "scripts/scan_patterns.py",
    "scripts/scan_bash_heredoc.py",
    "scripts/scan_bash_lexer.py",
    "scripts/scan_constants.py",
    "scripts/scan_format.py",
)
_THREAT_AND_CODEQL_FILES = (
    "references/threat-modeling.md",
    "references/codeql-scan.md",
    "references/stride-methodology.md",
    "templates/threat-model-template.md",
    "scripts/generate_threat_matrix.py",
    "scripts/generate_mitigation_roadmap.py",
    "scripts/validate_threat_model.py",
    "scripts/codeql/invoke_codeql_scan.py",
)


def test_description_carries_the_folded_triggers() -> None:
    description = frontmatter_description(read_text(_TEMPLATE))
    for phrase in ("STRIDE", "CWE-78", "command injection", "CodeQL", "SARIF", '"threat model"'):
        _verify(phrase in description, f"description lost {phrase!r}: {description!r}")
    for retired in _RETIRED:
        _verify(retired not in description, f"description still names {retired!r}")
    _verify(
        len(description) <= _DESCRIPTION_CAP,
        f"description is {len(description)} chars, cap {_DESCRIPTION_CAP}",
    )


@pytest.mark.parametrize("root", _RENDERED_ROOTS, ids=lambda p: str(p.relative_to(_ROOT)))
@pytest.mark.parametrize("relative", _SCANNER_FILES + _THREAT_AND_CODEQL_FILES)
def test_moved_files_ship_in_every_tree(root: Path, relative: str) -> None:
    path = root / "security-review" / relative
    _verify(path.is_file(), f"missing {path.relative_to(_ROOT)}")


@pytest.mark.parametrize("relative", _THREAT_AND_CODEQL_FILES)
def test_hermes_pack_keeps_threat_and_codeql_files(relative: str) -> None:
    path = _HERMES_ROOT / "security-review" / relative
    _verify(path.is_file(), f"missing {path.relative_to(_ROOT)}")


@pytest.mark.parametrize("relative", _SCANNER_FILES)
def test_hermes_pack_omits_the_cwe78_scanner(relative: str) -> None:
    path = _HERMES_ROOT / "security-review" / relative
    _verify(not path.exists(), f"{path.relative_to(_ROOT)} ships to Hermes")


@pytest.mark.parametrize("root", _RETIRED_ROOTS, ids=lambda p: str(p.relative_to(_ROOT)))
@pytest.mark.parametrize("retired", _RETIRED)
def test_retired_skill_tree_is_absent(root: Path, retired: str) -> None:
    path = root / retired
    _verify(not path.exists() and not path.is_symlink(), f"{path.relative_to(_ROOT)} still exists")


@pytest.mark.parametrize("retired", _RETIRED)
def test_template_is_absent(retired: str) -> None:
    path = _ROOT / "templates" / "skills" / f"{retired}.SKILL.md.tmpl"
    _verify(not path.exists(), f"{path.relative_to(_ROOT)} still exists")


def test_body_mode_table_points_at_each_reference() -> None:
    body = read_text(_TEMPLATE)
    for reference in ("security-scan.md", "threat-modeling.md", "codeql-scan.md"):
        link = f"[references/{reference}](references/{reference})"
        _verify(link in body, f"Modes table missing {link}")


@pytest.mark.parametrize(
    ("reference", "script"),
    [
        ("security-scan.md", "skills/security-review/scripts/scan_vulnerabilities.py"),
        ("threat-modeling.md", "skills/security-review/scripts/generate_threat_matrix.py"),
        ("codeql-scan.md", "skills/security-review/scripts/codeql/invoke_codeql_scan.py"),
    ],
)
def test_reference_runs_the_moved_script_path(reference: str, script: str) -> None:
    text = read_text(_SKILL_DIR / "references" / reference)
    _verify(script in text, f"{reference} does not run {script}")
    for retired in _RETIRED:
        _verify(f"skills/{retired}/" not in text, f"{reference} still runs a {retired} path")


def test_codeql_guard_scopes_the_moved_wrapper_only() -> None:
    spec = importlib.util.spec_from_file_location(
        "codeql_scanner_guard",
        _ROOT / "src" / "claude" / "skills" / "review" / "scripts" / "codeql_scanner_guard.py",
    )
    _verify(spec is not None and spec.loader is not None, "guard module not loadable")
    guard = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(guard)
    wrapper = "src/claude/skills/security-review/scripts/codeql/invoke_codeql_scan.py"
    scanner = "src/claude/skills/security-review/scripts/scan_vulnerabilities.py"
    _verify(guard.is_guarded_path(wrapper), "guard lost the moved CodeQL wrapper")
    _verify(not guard.is_guarded_path(scanner), "guard widened to the CWE-78 scanner")


@pytest.mark.parametrize(
    "script",
    [
        "scripts/scan_vulnerabilities.py",
        "scripts/generate_threat_matrix.py",
        "scripts/generate_mitigation_roadmap.py",
        "scripts/validate_threat_model.py",
        "scripts/codeql/invoke_codeql_scan.py",
    ],
)
def test_moved_script_runs_help_from_its_new_path(script: str) -> None:
    result = subprocess.run(
        [sys.executable, str(_SKILL_DIR / script), "--help"],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=60,
        check=False,
    )
    _verify(result.returncode == 0, f"{script} --help exit {result.returncode}: {result.stderr}")
