"""Tests for the SkillForge SemVer pattern.

The pattern follows SemVer 2.0.0. Before this, it accepted ``01.0.0`` and
rejected the valid ``1.0.0-rc-hotfix``. ``validate-skill.py`` imports the
pattern, so one test runs the validator on both versions.
"""

from __future__ import annotations

import re
import sys
from pathlib import Path

import pytest

from tests.lib.expectations import expect
from tests.lib.python_process import output
from tests.skills.skillforge.validator_support import expect_accepted, validate_demo

_SCRIPT_DIR = Path(__file__).resolve().parents[3] / ".claude" / "skills" / "skillforge" / "scripts"
_SAVED_SYS_PATH = list(sys.path)
sys.path.insert(0, str(_SCRIPT_DIR))
from _constants import SEMVER_REGEX

sys.path[:] = _SAVED_SYS_PATH


@pytest.mark.parametrize(
    "version",
    [
        "0.0.0",
        "1.0.0",
        "10.20.30",
        "1.0.0-rc-hotfix",
        "1.0.0-beta.1",
        "1.0.0-0.3.7",
        "1.0.0-x-y-z.--",
        "1.0.0+build.5",
        "1.0.0+001",
        "2.0.0-alpha.1+sha.5114f85",
    ],
)
def test_valid_semver_matches(version: str) -> None:
    assert re.match(SEMVER_REGEX, version)


@pytest.mark.parametrize(
    "version",
    [
        "01.0.0",
        "1.01.0",
        "1.0.01",
        "1.0",
        "1.0.0.0",
        "v1.0.0",
        "1.0.0-",
        "1.0.0-01",
        "1.0.0-beta..1",
        "1.0.0+",
        "1.0.0+build..5",
        "1.0.0\n",
        "1.٠.0",
        "",
    ],
)
def test_invalid_semver_is_rejected(version: str) -> None:
    assert not re.match(SEMVER_REGEX, version)


@pytest.mark.parametrize(("version", "warns"), [("1.0.0-rc-hotfix", False), ("01.0.0", True)])
def test_validator_applies_the_pattern(tmp_path: Path, version: str, *, warns: bool) -> None:
    result = validate_demo(tmp_path, "validate-skill.py", f"version: {version}\n")

    expect_accepted(result)
    expect(("Version should be semver format" in output(result)) == warns, output(result))
