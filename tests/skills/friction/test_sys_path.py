"""Loading the friction scripts leaves ``sys.path`` and the bare module names as they were."""

from __future__ import annotations

import sys

from tests.lib.expectations import expect_equal
from tests.skills.friction import skill_modules


def test_loading_the_scripts_leaves_sys_path_unchanged() -> None:
    # file_issue and read_state add their own directory for the sibling imports.
    before = list(sys.path)
    skill_modules.load_modules()
    expect_equal(sys.path, before)


def test_loading_the_scripts_leaves_no_bare_module_name_behind() -> None:
    for stem in skill_modules.STEMS:
        sys.modules.pop(stem, None)
    skill_modules.load_modules()
    expect_equal([stem for stem in skill_modules.STEMS if stem in sys.modules], [])
