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

REFERENCES_DIR = PROJECT_ROOT / ".claude" / "skills" / "review" / "references"
CANDIDATES = tuple(mod.discover_canonical_axes(REFERENCES_DIR))

LOG_DIR = ".project-toolkit/metrics/sol-loop"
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


def select(paths: list[str], **kwargs: object) -> dict:
    return mod.select_axes(changed_paths=paths, canonical_candidates=CANDIDATES, **kwargs)


def axes(result: dict) -> tuple[list[str], list[str]]:
    return result["canonical_selected"], result["local_selected"]


class TestRunFileAlone:
    @pytest.mark.parametrize("path", RUN_PATHS)
    def test_selects_only_the_always_on_axes(self, path):
        result = select([path])
        assert result["fail_closed"] is False
        assert result["unclassified_paths"] == []
        assert result["matched_categories"] == ["sol-loop-run-logs"]
        assert axes(result) == (sorted(mod.ALWAYS_ON_CANONICAL), [])

    @pytest.mark.parametrize("status", ["ok", "skipped", "unavailable", "escalated", "started"])
    def test_accepts_every_name_the_ledger_writes(self, tmp_path, status):
        """Built by the real writer, so a filename change there reds this test."""
        record = {
            "timestamp": "2026-12-12T16:06:22Z",
            "key": "fix/auth token@v2",
            "round": 1,
            "status": status,
        }
        first = ledger.write_run_log(record, tmp_path)
        collided = ledger.write_run_log(record, tmp_path)
        assert first is not None and collided is not None and first != collided
        for written in (first, collided):
            assert select([f"{LOG_DIR}/{written.name}"])["matched_categories"] == [
                "sol-loop-run-logs"
            ]

    def test_pinned_axis_still_selects(self):
        assert "security" in select([RUN], pinned=["security"])["canonical_selected"]

    def test_deep_still_selects_every_canonical_axis(self):
        assert set(select([RUN], deep=True)["canonical_selected"]) == set(CANDIDATES)

    @pytest.mark.parametrize("path", RUN_PATHS)
    def test_is_not_stranded(self, path):
        assert mod.unreviewable_paths([path]) == []


class TestRunFileBesideOtherPaths:
    @pytest.mark.parametrize("run", [RUN, SECURITY_RUN])
    @pytest.mark.parametrize(
        ("paths", "effects"),
        [
            (["src/app.py"], []),
            (["README.md"], []),
            (["tests/test_app.py", ".github/workflows/ci.yml"], []),
            # doc-accuracy cannot read Rust, so a run file must not be the
            # file that makes this effect select it.
            (["src/main.rs"], ["comments-or-docstrings"]),
        ],
    )
    def test_adds_no_axis(self, run, paths, effects):
        with_run = select([*paths, run], effects=effects)
        without = select(paths, effects=effects)
        assert with_run["fail_closed"] is False
        assert axes(with_run) == axes(without)

    def test_other_json_beside_code_still_routes_doc_accuracy(self):
        """Negative control: only run files leave the prose-and-code route."""
        assert mod._routes_doc_accuracy_by_combination(["src/app.py", "config/a.json"]) == [
            "config/a.json"
        ]


class TestOtherPathsStillFailClosed:
    @pytest.mark.parametrize(
        "path",
        [
            ".project-toolkit/metrics/summary.json",
            f"{LOG_DIR}/notes.json",
            f"{LOG_DIR}/20261212T160622Z-branch-ok.json",
            f"{LOG_DIR}/20261212T160622Z-branch-r1-ok.bin",
            f"{LOG_DIR}/20261212T160622Z-branch-r1-ok.json.bak",
            f"{LOG_DIR}/nested/20261212T160622Z-branch-r1-ok.json",
            "vendor/" + RUN,
            "metrics/sol-loop/20261212T160622Z-branch-r1-ok.json",
        ],
    )
    def test_lookalike_fails_closed(self, path):
        result = select([path])
        assert result["fail_closed"] is True
        assert result["unclassified_paths"] == [path]
        assert set(result["canonical_selected"]) == set(CANDIDATES)

    def test_code_in_the_log_directory_is_still_reviewed_as_code(self):
        result = select([f"{LOG_DIR}/20261212T160622Z-branch-r1-ok.py"])
        assert result["matched_categories"] == ["executable-code"]

    def test_unknown_path_beside_a_run_file_still_fails_closed(self):
        """Negative control: a run file must not launder its neighbor."""
        result = select([RUN, "some/unclassifiable/blob.bin"])
        assert result["fail_closed"] is True
        assert result["unclassified_paths"] == ["some/unclassifiable/blob.bin"]
        assert set(result["canonical_selected"]) == set(CANDIDATES)

    def test_unknown_effect_beside_a_run_file_still_fails_closed(self):
        assert select([RUN], effects=["not-an-effect"])["fail_closed"] is True
