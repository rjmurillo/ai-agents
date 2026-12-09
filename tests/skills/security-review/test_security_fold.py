"""Contract tests for the threat-modeling and codeql-scan fold.

The two skills folded into `security-review` (ADR-131 Amendment 2026-12-08).
Their procedures live in `references/threat-modeling.md` and
`references/codeql-scan.md`. The STRIDE scripts live in `scripts/`, the CodeQL
wrapper in `scripts/codeql/`, and the STRIDE template in `templates/`.
`security-scan` stays its own skill: the eval-gated `security` agent reads
`skills/security-scan/references/`, and ADR-127 forbids an agent edit without
run receipts. These tests pin what a later edit can break without another gate
noticing: the folded triggers in the `security-review` description, the moved
files in every rendered tree, the mode table, the CodeQL guard scope, the
retired skill trees, and the `security-scan` path the agent reads.
"""

from __future__ import annotations

import importlib.util
from pathlib import Path

import pytest

from tests.require_support import require as _verify
from tests.skills.fold_contract_support import frontmatter_description, read_text

_ROOT = Path(__file__).resolve().parents[3]
_DESCRIPTION_CAP = 200
_TEMPLATE = _ROOT / "templates" / "skills" / "security-review.SKILL.md.tmpl"
_RETIRED = ("threat-modeling", "codeql-scan")
_SKILL_DIR = _ROOT / "src" / "claude" / "skills" / "security-review"
_TREES = [
    _ROOT / ".claude" / "skills",
    *(
        _ROOT / "src" / host / "skills"
        for host in ("claude", "codex", "copilot-cli", "cursor", "muse")
    ),
]
_HERMES_ROOT = _ROOT / "src" / "hermes" / "project-toolkit-quality" / "skills"
_MOVED_FILES = (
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
    for phrase in ("STRIDE", "threat model", "CodeQL", "static analysis", "SARIF", "security-scan"):
        _verify(phrase in description, f"description lost {phrase!r}: {description!r}")
    for retired in _RETIRED:
        _verify(retired not in description, f"description still names {retired!r}")
    _verify(
        len(description) <= _DESCRIPTION_CAP,
        f"description is {len(description)} chars, cap {_DESCRIPTION_CAP}",
    )


@pytest.mark.parametrize("root", [*_TREES, _HERMES_ROOT], ids=lambda p: str(p.relative_to(_ROOT)))
@pytest.mark.parametrize("relative", _MOVED_FILES)
def test_moved_files_ship_in_every_tree(root: Path, relative: str) -> None:
    path = root / "security-review" / relative
    _verify(path.is_file(), f"missing {path.relative_to(_ROOT)}")


@pytest.mark.parametrize(
    "root",
    [*_TREES, _HERMES_ROOT, _ROOT / ".agents" / "skills"],
    ids=lambda p: str(p.relative_to(_ROOT)),
)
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
    for reference in ("threat-modeling.md", "codeql-scan.md"):
        link = f"[references/{reference}](references/{reference})"
        _verify(link in body, f"Modes table missing {link}")


@pytest.mark.parametrize(
    ("reference", "script"),
    [
        ("threat-modeling.md", "skills/security-review/scripts/generate_threat_matrix.py"),
        ("codeql-scan.md", "skills/security-review/scripts/codeql/invoke_codeql_scan.py"),
    ],
)
def test_reference_runs_the_moved_script_path(reference: str, script: str) -> None:
    text = read_text(_SKILL_DIR / "references" / reference)
    _verify(script in text, f"{reference} does not run {script}")
    for retired in _RETIRED:
        _verify(f"skills/{retired}/" not in text, f"{reference} still runs a {retired} path")


def test_security_agent_reference_path_still_resolves() -> None:
    agent = read_text(_ROOT / "src" / "claude" / "agents" / "security.md")
    _verify("skills/security-scan/references/" in agent, "security agent no longer names the path")
    for tree in _TREES:
        references = tree / "security-scan" / "references"
        _verify(references.is_dir(), f"missing {references.relative_to(_ROOT)}")


def test_codeql_guard_scopes_the_moved_wrapper_only() -> None:
    spec = importlib.util.spec_from_file_location(
        "codeql_scanner_guard",
        _ROOT / "src" / "claude" / "skills" / "review" / "scripts" / "codeql_scanner_guard.py",
    )
    if spec is None or spec.loader is None:
        pytest.fail("guard module not loadable")
    guard = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(guard)
    wrapper = "src/claude/skills/security-review/scripts/codeql/invoke_codeql_scan.py"
    stride = "src/claude/skills/security-review/scripts/validate_threat_model.py"
    _verify(guard.is_guarded_path(wrapper), "guard lost the moved CodeQL wrapper")
    _verify(not guard.is_guarded_path(stride), "guard widened to the STRIDE scripts")
