#!/usr/bin/env python3
"""DESIGN-REVIEW frontmatter validation for the pre-PR runner.

Extracted from ``scripts/validation/pre_pr.py`` (issue #2223). Validates the
YAML frontmatter of ``.project-toolkit/architecture/DESIGN-REVIEW-*.md`` files: required
fields, valid status and priority values, and blocking consistency. Re-exported
through ``pre_pr`` so callers and tests keep importing it from there.
"""

from __future__ import annotations

import re
import runpy
import sys
from pathlib import Path

import yaml

_REPO_ROOT = Path(__file__).resolve().parents[2]
if str(_REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(_REPO_ROOT))

from scripts.hook_utilities.frontmatter_block import load_frontmatter  # noqa: E402

_REQUIRED_FRONTMATTER_FIELDS = {"status", "priority", "blocking", "reviewer", "date"}
_VALID_STATUSES = {"APPROVED", "CONCERNS", "NEEDS_CHANGES", "NEEDS_ADR", "BLOCKED", "REJECTED"}
_VALID_PRIORITIES = {"P0", "P1", "P2"}
# The gate is not in a package, so load it by path. Its own reader decides what blocks.
_GATE = runpy.run_path(str(_REPO_ROOT / ".github/scripts/check_design_review_gate.py"))

# "Hard block proof" in .project-toolkit/factory/protocol.md says what counts.
_PROOF_SECTION_RE = re.compile(
    r"^## Hard Block Proof[ \t]*$(.*?)(?=^## |\Z)", re.MULTILINE | re.DOTALL
)
_PROOF_FIELDS = ("Exact action", "Irreversible or impossible because")


def _missing_proof_fields(text: str) -> list[str]:
    """Name the hard block proof fields that a review leaves out or empty.

    Only the presence of each field is checked. A reviewer judges if it is true.
    An unfilled ``[placeholder]`` or a bare ``...`` counts as empty.

    Returns:
        The missing field names, in the order of the template.
    """
    section = _PROOF_SECTION_RE.search(text)
    body = section.group(1) if section else ""
    missing: list[str] = []
    for field in _PROOF_FIELDS:
        value = re.search(rf"^\*\*{field}\*\*:[ \t]*(\S.*)$", body, re.MULTILINE)
        filled = re.sub(r"\[[^\]]*\]", "", value.group(1)) if value else ""
        if not re.search(r"\w", filled):
            missing.append(field)
    return missing


def validate_design_review_frontmatter(repo_root: Path) -> bool:
    """Validate YAML frontmatter in DESIGN-REVIEW documents.

    Checks all .project-toolkit/architecture/DESIGN-REVIEW-*.md files for:
    - Presence of YAML frontmatter
    - Required fields (status, priority, blocking, reviewer, date)
    - Valid status and priority values
    - Blocking consistency (blocking=true when the merge gate blocks the review)
    - Hard block proof in the body when status is BLOCKED

    The summary names each review that the merge gate blocks. It calls
    ``check_review_file`` of the gate, so it ignores ``blocking`` and also names a
    review that fails a check above.

    Returns True if all files pass or no files exist.
    """
    review_dir = repo_root / ".project-toolkit" / "architecture"
    if not review_dir.is_dir():
        print("[WARNING] No .project-toolkit/architecture/ directory found")
        return True

    review_files = sorted(review_dir.glob("DESIGN-REVIEW-*.md"))
    if not review_files:
        print("No DESIGN-REVIEW files found. Nothing to validate.")
        return True

    print(f"Validating {len(review_files)} DESIGN-REVIEW file(s)...")

    all_passed = True
    blocking_reviews: list[str] = []

    for filepath in review_files:
        text = filepath.read_text(encoding="utf-8")
        frontmatter = load_frontmatter(text, yaml)

        gate_result = _GATE["check_review_file"](str(filepath))
        if gate_result.is_blocking:
            blocking_reviews.append(f"{filepath.name} ({gate_result.verdict})")

        if frontmatter is None:
            print(f"  [FAIL] {filepath.name}: missing YAML frontmatter")
            all_passed = False
            continue

        # Check required fields
        missing = _REQUIRED_FRONTMATTER_FIELDS - set(frontmatter.keys())
        if missing:
            print(f"  [FAIL] {filepath.name}: missing fields: {', '.join(sorted(missing))}")
            all_passed = False
            continue

        # Validate status value
        status = str(frontmatter["status"]).strip()
        if status not in _VALID_STATUSES:
            print(f"  [FAIL] {filepath.name}: invalid status '{status}'")
            all_passed = False

        # Validate priority value
        priority = str(frontmatter["priority"]).strip()
        if priority not in _VALID_PRIORITIES:
            print(f"  [FAIL] {filepath.name}: invalid priority '{priority}'")
            all_passed = False

        # Check blocking consistency
        blocking = frontmatter.get("blocking", False)
        if gate_result.is_blocking and blocking is not True:
            print(
                f"  [WARNING] {filepath.name}: status '{status}' at {priority} "
                "should have blocking: true"
            )

        if status == "BLOCKED" and (absent := _missing_proof_fields(text)):
            print(
                f"  [FAIL] {filepath.name}: BLOCKED without hard block proof. In a section "
                f"'## Hard Block Proof', fill: {', '.join(f'**{name}**' for name in absent)}. "
                "Add the proof, or use the status that fits."
            )
            all_passed = False
            continue

        print(f"  [PASS] {filepath.name} (status={status}, blocking={blocking})")

    if blocking_reviews:
        print()
        print(f"[WARNING] {len(blocking_reviews)} blocking review(s) detected:")
        for review in blocking_reviews:
            print(f"  - {review}")
        print(
            "  synthesis-panel-gate.yml fails on every PR that changes a DESIGN-REVIEW file "
            "until they are settled"
        )

    return all_passed
