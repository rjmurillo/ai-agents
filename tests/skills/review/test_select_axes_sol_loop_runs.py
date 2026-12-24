"""Committed sol-loop run files no longer change the axis selection (issue #8125).

The sol-loop skill commits one JSON run file per round with the branch it
reviewed. Those paths matched no risk row, so every such branch failed closed
onto all canonical axes. A run file is a record, so it classifies under an
axis-free category that also excludes every other row: its filename carries
the branch name, and a word such as ``security`` there describes no change.
"""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

from tests.lib.expectations import expect, expect_equal

TESTS_SKILLS_DIR = str(Path(__file__).resolve().parents[1])
PROJECT_ROOT = Path(__file__).resolve().parents[3]
if TESTS_SKILLS_DIR not in sys.path:
    sys.path.insert(0, TESTS_SKILLS_DIR)

from claude_skills_import import import_skill_script

mod = import_skill_script(
    ".claude/skills/review/scripts/select_axes.py",
    module_name="review_select_axes_sol_loop_runs",
)
ledger = import_skill_script(
    ".claude/skills/sol-loop/scripts/sol_ledger.py",
    module_name="sol_ledger_for_select_axes",
)
sol_loop = import_skill_script(
    ".claude/skills/sol-loop/scripts/sol_loop.py",
    module_name="sol_loop_for_select_axes",
)
doc_trigger = import_skill_script(
    ".claude/skills/test/scripts/doc_accuracy_trigger.py",
    module_name="doc_accuracy_trigger_for_select_axes",
)

REFERENCES_DIR = PROJECT_ROOT / ".claude" / "skills" / "review" / "references"
CANDIDATES = tuple(mod.discover_canonical_axes(REFERENCES_DIR))
ALWAYS_ON = sorted(mod.ALWAYS_ON_CANONICAL)
CATEGORY = "sol-loop-run-logs"

# From the writer's own constant, so moving the log directory reds these tests.
LOG_DIR = f".project-toolkit/{sol_loop.LOG_SUBDIR}"
JSON_READERS = ["doc-accuracy", "taste-lints"]
RUN = f"{LOG_DIR}/20261212T160622Z-t3-a3-agent-receipts-r1-ok.json"
SECURITY_RUN = (
    f"{LOG_DIR}/20261126T060417Z-t3-ws2b-retire-invoke-precommit-security-r1-unavailable.json"
)
RUN_PATHS = [
    RUN,
    SECURITY_RUN,
    f"{LOG_DIR}/20261212T160415Z-t3-a3-agent-receipts-r1-started.json",
    f"{LOG_DIR}/20261212T160415Z-pr-8009-r2-skipped-1.json",
    f"{LOG_DIR}/20261212T160415Z-feat-auth_test.spec-r12-escalated.json",
    RUN.replace("/", "\\"),
]


def select(paths, *, effects=(), pinned=(), deep=False):
    return mod.select_axes(paths, CANDIDATES, effects, pinned, deep=deep)


def expect_selection(result, canonical, local):
    expect(not result["fail_closed"], "the run failed closed")
    expect_equal((result["canonical_selected"], result["local_selected"]), (canonical, local))


def expect_fail_closed(result, unclassified):
    expect(result["fail_closed"], "the run did not fail closed")
    expect_equal(result["unclassified_paths"], unclassified)
    expect_equal(result["canonical_selected"], sorted(CANDIDATES))


@pytest.mark.parametrize("path", RUN_PATHS)
def test_run_file_alone_selects_only_the_always_on_axes(path):
    result = select([path])
    expect_selection(result, ALWAYS_ON, [])
    expect_equal(result["matched_categories"], [CATEGORY])
    expect_equal(result["unclassified_paths"], [])
    expect_equal(mod.unreviewable_paths([path]), [])


@pytest.mark.parametrize("status", ["ok", "skipped", "unavailable", "escalated", "started"])
def test_accepts_every_name_the_ledger_writes(tmp_path, status):
    """Built by the real writer, so a filename change there reds this test."""
    record = {
        "timestamp": "2026-12-12T16:06:22Z",
        "key": "fix/auth token@v2",
        "round": 1,
        "status": status,
    }
    names = {ledger.write_run_log(record, tmp_path).name for _ in range(2)}
    expect_equal(len(names), 2)
    for name in names:
        expect_equal(select([f"{LOG_DIR}/{name}"])["matched_categories"], [CATEGORY])


def test_pinned_axis_still_selects():
    expect("security" in select([RUN], pinned=["security"])["canonical_selected"], "pin was lost")


def test_deep_still_reviews_the_run_file():
    """Every canonical axis, plus the two local scanners that read JSON."""
    result = select([RUN], deep=True)
    expect_equal(result["canonical_selected"], sorted(CANDIDATES))
    expect_equal(result["local_selected"], JSON_READERS)


@pytest.mark.parametrize("run", [RUN, SECURITY_RUN])
@pytest.mark.parametrize(
    ("paths", "effects"),
    [
        (["src/app.py"], []),
        (["README.md"], []),
        (["tests/test_app.py", ".github/workflows/ci.yml"], []),
        # doc-accuracy cannot read Rust, so a run file must not be the file
        # that makes this effect select it.
        (["src/main.rs"], ["comments-or-docstrings"]),
    ],
)
def test_run_file_adds_no_axis_beside_other_paths(run, paths, effects):
    without = select(paths, effects=effects)
    expect_selection(
        select([*paths, run], effects=effects),
        without["canonical_selected"],
        without["local_selected"],
    )


def test_other_json_beside_code_still_routes_doc_accuracy():
    """Negative control: only run files leave the prose-and-code route."""
    result = select(["src/app.py", "tests/fixtures/a.json"])
    expect("doc-accuracy" in result["local_selected"], "prose-and-code route was lost")


@pytest.mark.parametrize(
    "path",
    [
        ".project-toolkit/metrics/summary.json",
        f"{LOG_DIR}/notes.json",
        f"{LOG_DIR}/notes-r1-ok.json",
        f"{LOG_DIR}/20261212T160622Z-branch-ok.json",
        f"{LOG_DIR}/20261212T160622Z-branch-r1-ok.v2.json",
        f"{LOG_DIR}/20261212T160622Z-x/y-r1-ok.json",
        f"{LOG_DIR}/20261212T160622Z-branch-r1-ok.bin",
        f"{LOG_DIR}/20261212T160622Z-branch-r1-ok.json.bak",
        f"{LOG_DIR}/nested/20261212T160622Z-branch-r1-ok.json",
        "vendor/" + RUN,
        "metrics/sol-loop/20261212T160622Z-branch-r1-ok.json",
    ],
)
def test_lookalike_fails_closed(path):
    expect_fail_closed(select([path]), [path])


@pytest.mark.parametrize(
    ("name", "category"),
    [
        ("20261212T160622Z-branch-r1-ok.py", "executable-code"),
        ("security-notes.json", "auth-secrets-execution"),
        ("README.md", "docs-and-instructions"),
    ],
)
def test_other_file_in_the_log_directory_keeps_its_own_category(name, category):
    expect_equal(select([f"{LOG_DIR}/{name}"])["matched_categories"], [category])


def test_unknown_path_beside_a_run_file_still_fails_closed():
    """Negative control: a run file must not launder its neighbor."""
    blob = "some/unclassifiable/blob.bin"
    result = select([RUN, blob])
    expect_fail_closed(result, [blob])
    expect_equal(result["local_selected"], JSON_READERS)


def test_unknown_effect_beside_a_run_file_still_fails_closed():
    expect_fail_closed(select([RUN], effects=["not-an-effect"]), [])


def test_run_file_alone_skips_the_documentation_trigger():
    """The `/test` Gate 5 trigger imports this classifier, so it skips too."""
    result = doc_trigger.decide([RUN], [], "origin/main", doc_trigger.load_classifier())
    expect_equal(result["decision"], "skip")
