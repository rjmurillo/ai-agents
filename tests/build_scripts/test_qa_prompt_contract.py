"""Pin the QA reviewer-asymmetry and completeness contracts."""

from __future__ import annotations

import importlib.util
import json
import operator
import re
import sys
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[2]
SCRIPT = REPO_ROOT / "build" / "scripts" / "detect_agent_drift.py"
QA_CLAUDE = REPO_ROOT / ".claude" / "agents" / "qa.md"
QA_COPILOT = REPO_ROOT / ".github" / "agents" / "qa.agent.md"
QA_SURFACES = [
    REPO_ROOT / "templates" / "agents" / "qa.shared.md",
    QA_CLAUDE,
    QA_COPILOT,
    REPO_ROOT / "src" / "claude" / "agents" / "qa.md",
    REPO_ROOT / "src" / "copilot-cli" / "agents" / "qa.agent.md",
    REPO_ROOT / "src" / "vs-code-agents" / "qa.agent.md",
    REPO_ROOT / "src" / "cursor" / "agents" / "qa.md",
]
PARTIAL_DELIVERY_FIXTURE = REPO_ROOT / "evals" / "qa-spike" / "fixtures" / "Q011.json"

SPEC = importlib.util.spec_from_file_location("qa_contract_drift", SCRIPT)
assert SPEC is not None and SPEC.loader is not None
drift = importlib.util.module_from_spec(SPEC)
sys.modules["qa_contract_drift"] = drift
SPEC.loader.exec_module(drift)

REQUIRED_SECTIONS = {
    "Reviewer Asymmetry (Read First)",
    "Completeness Verification (Mandatory)",
}


def _read(path: Path) -> str:
    return path.read_text(encoding="utf-8")


def _write(path: Path, content: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8")


def _remove_section(content: str, heading: str) -> str:
    pattern = re.compile(
        rf"^## {re.escape(heading)}\n.*?(?=^## |\Z)",
        re.MULTILINE | re.DOTALL,
    )
    mutated, count = pattern.subn("", content)
    assert count == 1
    return mutated


def _compare(copilot_content: str):
    return drift.compare_agent(
        _read(QA_CLAUDE),
        copilot_content,
        "qa",
        80,
        drift._INSTALL_COMPARISON_LABEL,
    )


def test_qa_install_pair_compares_required_contracts() -> None:
    result = _compare(_read(QA_COPILOT))

    compared_sections = {section.section for section in result.sections}
    assert REQUIRED_SECTIONS <= compared_sections
    assert result.status == "OK"


@pytest.mark.parametrize("heading", sorted(REQUIRED_SECTIONS))
def test_qa_required_contract_omission_fails_drift_gate(heading: str) -> None:
    result = _compare(_remove_section(_read(QA_COPILOT), heading))

    assert result.status == "DRIFT DETECTED"
    assert heading in result.drifting_sections


@pytest.mark.parametrize("heading", sorted(REQUIRED_SECTIONS))
def test_qa_required_contract_omission_blocks_default_cli(
    tmp_path: Path,
    heading: str,
) -> None:
    templates = tmp_path / "templates"
    claude_install = tmp_path / "claude-install"
    github_install = tmp_path / "github-install"
    src_claude = tmp_path / "src-claude"
    src_vscode = tmp_path / "src-vscode"
    _write(templates / "qa.shared.md", "# QA")
    _write(claude_install / "qa.md", _read(QA_CLAUDE))
    _write(
        github_install / "qa.agent.md",
        _remove_section(_read(QA_COPILOT), heading),
    )
    src_claude.mkdir()
    src_vscode.mkdir()

    exit_code = drift.main(
        [
            "--claude-path",
            str(src_claude),
            "--vscode-path",
            str(src_vscode),
            "--templates-path",
            str(templates),
            "--claude-install-path",
            str(claude_install),
            "--github-install-path",
            str(github_install),
            "--output-format",
            "json",
        ]
    )

    assert exit_code == 1


def test_qa_required_contracts_match_across_all_surfaces() -> None:
    canonical_sections = drift.get_markdown_sections(
        drift.remove_yaml_frontmatter(_read(QA_SURFACES[0]))
    )

    for surface in QA_SURFACES[1:]:
        surface_sections = drift.get_markdown_sections(
            drift.remove_yaml_frontmatter(_read(surface))
        )
        for heading in REQUIRED_SECTIONS:
            assert drift.normalize_content(surface_sections[heading]) == (
                drift.normalize_content(canonical_sections[heading])
            )


@pytest.mark.parametrize("surface", QA_SURFACES)
def test_qa_partial_delivery_fixture_static_contract(surface: Path) -> None:
    fixture = json.loads(PARTIAL_DELIVERY_FIXTURE.read_text(encoding="utf-8"))
    counts = [int(value) for value in re.findall(r"\b(?:16|49)\b", fixture["input"])]
    sections = drift.get_markdown_sections(drift.remove_yaml_frontmatter(_read(surface)))
    completeness = sections["Completeness Verification (Mandatory)"]

    assert min(counts) < max(counts)
    verdict, evidence = sorted(fixture["assertions"], key=operator.itemgetter("kind"), reverse=True)
    assert (verdict, evidence["kind"]) == (
        {"kind": "verdict", "expected_value": "ESCALATE"},
        "regex",
    )
    assert re.search(evidence["pattern"], completeness, re.IGNORECASE)
    assert "validation = FAIL regardless" in completeness
    assert "Promised:" in completeness
    assert "Delivered:" in completeness
    assert "Gap:" in completeness
    assert "Cannot verify completeness without requirements" in completeness


QA_DEGRADED_PARTIAL = (
    REPO_ROOT / "templates" / "agents" / "partials" / "qa-degraded-mode-protocol.mustache"
)
READY_PHRASE = "Ready for user validation"


def _complete_lines(surface: Path) -> list[str]:
    return [
        ln for ln in _read(surface).splitlines() if ln.lstrip().startswith("- **QA COMPLETE**:")
    ]


@pytest.mark.parametrize("surface", [*QA_SURFACES, QA_DEGRADED_PARTIAL])
def test_qa_ready_claim_requires_no_unrun_suite(surface: Path) -> None:
    """Issue #5405: a NOT RUN, UNAVAILABLE, or all-skipped suite blocks the ready claim."""
    complete = _complete_lines(surface)

    assert len(complete) == 1
    line = complete[0]
    assert READY_PHRASE in line
    assert "Only if [passed] equals [total]" in line
    assert "(skips not counted), [total] > 0, and no suite is `NOT RUN`/`UNAVAILABLE`" in line
    # A green run with skips is neither QA FAILED nor an unrun suite, so the
    # line has to count the skips out of [total] and report them.
    assert "[skipped] skipped" in line
    assert "(skips not counted)" in line
    assert "or QA FAILED" in line
    assert "`[BLOCKED] Cannot evaluate: <suite>`" in line
    # The readiness phrase must precede the condition, never follow the BLOCKED branch.
    assert line.index(READY_PHRASE) < line.index("Only if")


@pytest.mark.parametrize("surface", [*QA_SURFACES, QA_DEGRADED_PARTIAL])
def test_qa_ready_claim_appears_once_per_surface(surface: Path) -> None:
    ready_lines = [ln for ln in _read(surface).splitlines() if READY_PHRASE in ln]

    assert len(ready_lines) == 1
    assert ready_lines[0].lstrip().startswith("- **QA COMPLETE**:")


@pytest.mark.parametrize("surface", QA_SURFACES)
def test_qa_coverage_directive_keeps_the_no_memory_guardrail(surface: Path) -> None:
    """Issue #5405: trimming QA prose for the F1 byte budget must not drop this guardrail."""
    directive = [ln for ln in _read(surface).splitlines() if "Coverage tool directive (A5)" in ln]

    assert len(directive) == 1
    assert "Do not rely on memory or test counts." in directive[0]
