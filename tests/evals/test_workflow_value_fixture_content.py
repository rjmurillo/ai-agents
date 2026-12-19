"""Test that the fixture content did not change when the files moved into part files.

The hashes below come from the single `files.json` of each fixture at commit
`110cf2e144` (2026-12-15), before the split into `files-<n>.json` parts. Each hash is the
sha256 of `json.dumps(section, sort_keys=True)` for one section of one fixture. The
loader merges the parts, so an equal hash proves the merged content is the same.
"""

from __future__ import annotations

import hashlib
import json
from typing import TYPE_CHECKING

import pytest

from evals.workflow_value import wv_fixture as fx
from tests.require_support import require_equal as verify_equal

if TYPE_CHECKING:
    from evals.workflow_value.wv_types import Json

SECTIONS = ("base_files", "pr_files")
EXPECTED = {
    "csvmerge": {
        "base_files": ("fc591e30a40006931afb6aba3910a35d86c8672cc6efcf04aeea90aae2353ee5"),
        "pr_files": ("b4493283ae33834d287cc31f52a08bc84e8e1174a28432324ae3bfaaa46d8398"),
    },
    "duration": {
        "base_files": ("17624d8c832f0bc2205fa623266f0791a19861b063a4fbe78e4fa389e11061e3"),
        "pr_files": ("cc25f067da2f871c1d38644fdf3aa308878ef7f4d35911c1b7d55e28238d1a9f"),
    },
    "ratelimit": {
        "base_files": ("34fda526f79c1bdf6b6ebefa35f1723a991d63a86d0e6a43ff3ef34626863867"),
        "pr_files": ("5af71a0052fb233dba28733f5f48800cdde4e1e8a5ba374e6ab2897944cda8a7"),
    },
    "semverx": {
        "base_files": ("f0939e64a39c170239d4ac7017c78e18ccfda1aa54af30346965831eabf2fe3c"),
        "pr_files": ("93ddcdf3fe21fb63cbf0a88adb35aec82322f1b80e90ef8259efc81dee5dfb6e"),
    },
    "slugger": {
        "base_files": ("cbe876b5457124e8523b9a3f969750bb95d2921c669b06a68483d34a8d3c7621"),
        "pr_files": ("a5e7060b873dab885a09d0c49d426ce9801e56eb58483ae72b6ff610d123471c"),
    },
    "ttlcache": {
        "base_files": ("86c60f35dedbbc713cfebbf414d17bd61b2d39637f234e6ec6a80e4ef6d0383c"),
        "pr_files": ("3d6c2d87bbc6664fb7f3e67588f2598b1549570dcaade8230e4dbb3f3e9cbcec"),
    },
}


def _digest(section: Json) -> str:
    return hashlib.sha256(json.dumps(section, sort_keys=True).encode("utf-8")).hexdigest()


def test_the_expected_table_covers_every_shipped_fixture() -> None:
    verify_equal(sorted(EXPECTED), fx.names())
    verify_equal([sorted(sections) for sections in EXPECTED.values()], [sorted(SECTIONS)] * 6)


@pytest.mark.parametrize("name", sorted(EXPECTED))
@pytest.mark.parametrize("section", SECTIONS)
def test_merged_section_has_the_hash_of_the_old_single_file(name: str, section: str) -> None:
    verify_equal(_digest(fx.load(name)[section]), EXPECTED[name][section])
