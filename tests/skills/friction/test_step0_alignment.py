"""file_issue sees a Step 0 section exactly as the delegated parser does."""

from __future__ import annotations

import importlib.util
import sys
from typing import TYPE_CHECKING

import pytest

from tests.lib.expectations import expect, expect_equal
from tests.skills.friction.fake_runner import FakeRunner, file_with
from tests.skills.friction.friction_bodies import VALID_MEASURED
from tests.skills.friction.skill_modules import file_issue, gh_runner

if TYPE_CHECKING:
    from pathlib import Path
    from types import ModuleType

STEP0 = "\n## Step 0\n\n### Q3\n\nx\n\n### Q5\n\ny\n"
BODIES = {
    "no step 0": VALID_MEASURED,
    "real step 0": VALID_MEASURED + STEP0,
    "step 0 in a backtick fence": VALID_MEASURED + "\n```md\n## Step 0\n```\n",
    "step 0 in a tilde fence": VALID_MEASURED + "\n~~~\n## Step 0\n~~~\n",
    "step 0 in a long fence": VALID_MEASURED + "\n````\n## Step 0\n```\n````\n",
    "step 0 in a comment": VALID_MEASURED + "\n<!--\n## Step 0\n-->\n",
    "unclosed fence": VALID_MEASURED + "\n```\n## Step 0\n",
    "fence then real step 0": VALID_MEASURED + "\n```\nx\n```\n" + STEP0,
    "step 0 with a suffix": VALID_MEASURED + "\n## Step 0 notes\n",
    "step 0.5 is not step 0": VALID_MEASURED + "\n## Step 0.5\n",
    "indented heading": VALID_MEASURED + "\n   ## Step 0\n",
    "heading too indented": VALID_MEASURED + "\n    ## Step 0\n",
}


def _provenance() -> ModuleType:
    path = gh_runner.PLUGIN_ROOT / "skills" / "github" / "scripts" / "issue" / "issue_provenance.py"
    spec = importlib.util.spec_from_file_location("friction_test_issue_provenance", path)
    if spec is None or spec.loader is None:
        pytest.fail(f"cannot load {path}")
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    try:
        spec.loader.exec_module(module)
    finally:
        sys.modules.pop(spec.name, None)
    return module


@pytest.mark.parametrize("name", sorted(BODIES))
def test_the_step0_check_agrees_with_the_delegated_parser(name: str) -> None:
    parser = _provenance()
    body = BODIES[name]
    # The parser keeps the section finder private. Read it by name: this is the parity check.
    section_of = vars(parser)["_step0_section"]
    expect_equal(file_issue.has_visible_step0(body), section_of(body) is not None)


@pytest.mark.parametrize(
    "name",
    [
        "step 0 in a backtick fence",
        "step 0 in a tilde fence",
        "step 0 in a comment",
        "unclosed fence",
    ],
)
def test_a_hidden_step0_example_still_gets_the_fallback_answers(tmp_path: Path, name: str) -> None:
    runner = FakeRunner()
    expect_equal(file_with(tmp_path, runner, body=BODIES[name]), 0)
    create = runner.args_for("new_issue.py")
    expect("--signal" in create and "--blocked-by" in create, "the fallback answers are missing")


def test_a_real_step0_section_still_omits_the_fallback_answers(
    tmp_path: Path,
) -> None:
    runner = FakeRunner()
    expect_equal(file_with(tmp_path, runner, body=BODIES["real step 0"]), 0)
    create = runner.args_for("new_issue.py")
    expect("--signal" not in create and "--blocked-by" not in create, "Step 0 flags passed twice")


def test_the_source_labels_match_the_delegated_parser() -> None:
    expect_equal(file_issue.SOURCE_LABELS, _provenance().SOURCE_LABELS)
