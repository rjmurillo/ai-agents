"""ADO pipeline policies run through the driver instead of inline Bash (#6576).

The policy verdicts, timeouts, and host failures are exercised against fake CLIs
in tests/skills/ship/test_ship_preflight.py. These checks pin the calling contract.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

import pytest

from tests.commands.test_ship_first_pr_ordering import HARNESS_SKILLS, driver_calls, phases
from tests.require_support import require as verify
from tests.require_support import require_equal as verify_equal

if TYPE_CHECKING:
    from pathlib import Path


@pytest.mark.parametrize("skill", HARNESS_SKILLS, ids=[p.parents[2].name for p in HARNESS_SKILLS])
def test_ado_preflight_and_discharge_use_driver(skill: Path) -> None:
    workflow = phases(skill.read_text(encoding="utf-8"))
    verify_equal(
        driver_calls(workflow["Preflight"]),
        [
            (
                "ship_preflight.py",
                "--output-format human --check tree --check reviewed --check pipeline",
            )
        ],
    )
    verify_equal(
        driver_calls(workflow["Discharge"]),
        [("ship_preflight.py", "--output-format human --check pipeline --pr <number>")],
    )
    verify("For either host" in workflow["Discharge"])
    verify("publish `PR:` line" in workflow["Discharge"])
    verify("NEXT: publish-then-discharge" in workflow["Preflight"])


@pytest.mark.parametrize("skill", HARNESS_SKILLS, ids=[p.parents[2].name for p in HARNESS_SKILLS])
def test_ado_has_no_manual_policy_or_branch_build_fallback(skill: Path) -> None:
    text = skill.read_text(encoding="utf-8")
    verify("az repos pr policy" not in text)
    verify("az pipelines build" not in text)
    verify("ado-policy-wait.md" not in text)
    verify(not (skill.parent / "references" / "ado-policy-wait.md").exists())
    verify((skill.parent / "references" / "stops.md").is_file())
