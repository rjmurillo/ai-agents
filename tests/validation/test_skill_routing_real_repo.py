"""Real-repository coverage for the skill routing-role gate."""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

_REPO_ROOT = Path(__file__).resolve().parents[2]
_VALIDATION = _REPO_ROOT / "scripts" / "validation"
if str(_VALIDATION) not in sys.path:
    sys.path.insert(0, str(_VALIDATION))

import check_skill_routing_roles as gate


def test_the_real_repository_passes_the_gate() -> None:
    """A gate must eventually be green against the corpus it ships with
    (ci-scripts MUST 13).

    This currently fails: TASK-047 step 4 (adding a `metadata.routing` block
    to every `templates/skills/*.SKILL.md.tmpl`) is being done in a parallel
    change and has not landed on this branch yet. That is expected here, not
    a defect in this test; issue #5384 tracks the classification work. This
    test is written as a hard failure, not skipped or marked xfail, so CI
    shows the true state of the catalog once both changes land together.
    """
    if gate.validate_skill_routing_roles(_REPO_ROOT) is not True:
        pytest.fail("the routing-role gate fails on the real repository")
