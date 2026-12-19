"""Tests that the README freeze paragraph matches `wv_freeze`.

The paragraph names the keys of the `frozen` block, the files that stay outside the manifest,
and the file that holds the command runner. A change to the code without a change to the text
fails here.
"""

from __future__ import annotations

import re
from pathlib import Path

from evals.workflow_value import wv_freeze
from tests.evals.workflow_value_freeze_support import _repo
from tests.require_support import require as verify
from tests.require_support import require_equal as verify_equal

README = (wv_freeze.HERE / "README.md").read_text(encoding="utf-8")
NUMBERS = {1: "one", 2: "two", 3: "three", 4: "four", 5: "five", 6: "six", 7: "seven", 8: "eight"}
NINE = {9: "Nine", 8: "Eight", 10: "Ten", 11: "Eleven"}


def _paragraph() -> str:
    start = README.index("`wv_freeze.py write` sets `status`")
    return README[start : README.index("\n", start)]


def test_the_readme_names_each_key_that_write_stores(tmp_path: Path) -> None:
    repo = _repo(tmp_path)
    keys = sorted(
        wv_freeze.write(repo / "evals" / "workflow_value" / "protocol.json", repo)["frozen"]
    )
    text = _paragraph()
    verify(f"a `frozen` block with {NUMBERS[len(keys)]} keys" in text, text[:200])
    for key in keys:
        verify(f"`{key}`" in text, f"the README paragraph does not name {key}")


def test_the_readme_names_no_key_that_write_no_longer_stores() -> None:
    verify("runner_sha256" not in _paragraph().replace("`runner_sha256` key", ""))


def test_the_readme_unfrozen_list_matches_the_code() -> None:
    text = _paragraph()
    start = text.index("names each of them:")
    sentence = text[start : text.index("`wv_report_gate.py`")]
    named = set(re.findall(r"`(wv_[a-z_]+\.py)`", sentence))
    expected = {Path(name).name for name in wv_freeze.UNFROZEN}
    verify_equal(named, expected)
    verify(f"{NINE[len(expected)]} files stay outside the manifest" in text, sentence[:80])


def test_the_command_runner_is_a_file_of_the_manifest() -> None:
    names = wv_freeze.manifest(wv_freeze.REPO)
    verify(f"{wv_freeze.PACKAGE}/forge/runner.py" in names)
    verify("The command runner is `forge/runner.py`, a file of the manifest" in _paragraph())
