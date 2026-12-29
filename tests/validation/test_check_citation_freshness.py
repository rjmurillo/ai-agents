"""Citation freshness gate: added ``path:line`` claims verified against HEAD.

Issue #5337. The positive/negative pairs reproduce the real stale shapes PR
#5336 repaired; scope-boundary, diff-parsing, and wiring coverage lives in
the sibling ``test_check_citation_freshness_scope.py``.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from tests.validation.citation_freshness_helpers import (
    GONE,
    TARGET,
    _add_doc,
    _repo,
    _run,
    checker,
)


def _is_exempt_citing_file(path: str) -> bool:
    """Call the exemption predicate from the module that defines it."""
    from scripts.validation.citation_exemptions import _is_exempt_citing_file as exempt

    return exempt(path)


@pytest.mark.parametrize(
    "path",
    (
        ".project-toolkit/planning/impact-analysis.md",
        ".project-toolkit/pr-comments/PR-42/comments.md",
        ".project-toolkit/qa/pre-pr-validation.md",
        ".project-toolkit/retrospective/2026-08-31-change.md",
    ),
)
def test_generated_project_toolkit_artifacts_are_exempt(path: str) -> None:
    """Generated reports retain the historical-artifact citation policy."""
    assert _is_exempt_citing_file(path)


@pytest.mark.parametrize("tree", ["agent-rewrites", "skill-rewrites"])
def test_rewrite_aggregate_is_a_point_in_time_record(tree: str) -> None:
    """Both receipt formats bind the raw host result, including model replies."""
    path = f"evals/{tree}/review/2026-12-19-baseline-1/aggregate-result.json"
    if not _is_exempt_citing_file(path):
        pytest.fail(f"{path} should be exempt")


@pytest.mark.parametrize("tree", ["agent-rewrites", "skill-rewrites"])
@pytest.mark.parametrize(
    "relative",
    [
        "review/2026-12-19-baseline-1/receipt.json",
        "review/notes.md",
        "review/aggregate-result.json",
        "review/pass/nested/aggregate-result.json",
    ],
)
def test_other_rewrite_files_stay_policed(tree: str, relative: str) -> None:
    """Only the aggregate at the pass level carries the recorded replies."""
    path = f"evals/{tree}/{relative}"
    if _is_exempt_citing_file(path):
        pytest.fail(f"{path} should stay policed")


@pytest.mark.parametrize(
    ("path", "exempt"),
    (
        (".project-toolkit/metrics/sol-loop/20261124T013251Z-branch-r1-ok.json", True),
        (".project-toolkit/metrics/sol-loop/README.md", False),
        (".project-toolkit/metrics/sol-loop/nested/run.json", False),
        (".project-toolkit/metrics/other/run.json", False),
    ),
)
def test_sol_loop_run_logs_are_point_in_time_records(path: str, exempt: bool) -> None:
    """A sol-loop log pins each finding to the reviewed head, so later fixes move its lines."""
    assert _is_exempt_citing_file(path) is exempt


@pytest.mark.parametrize(
    ("path", "exempt"),
    (
        (".project-toolkit/factory/cradle/scenarios/issue-7037-example.json", True),
        (".project-toolkit/factory/cradle/scenarios/nested/issue.json", False),
        (".project-toolkit/factory/cradle/scenarios/README.md", False),
        (".project-toolkit/factory/cradle/README.md", False),
        (".project-toolkit/factory/cradle/registrations/run.json", False),
    ),
)
def test_cradle_scenarios_quote_an_issue_at_an_old_base(path: str, exempt: bool) -> None:
    """A scenario holds the issue text of its own base commit, so HEAD lines do not apply."""
    assert _is_exempt_citing_file(path) is exempt


@pytest.mark.parametrize(
    ("path", "exempt"),
    (
        ("src/hermes/project-toolkit-delivery/skills/github/fix-ci.md", True),
        ("src/hermes/project-toolkit-delivery/lib/github_core/output.py", True),
        ("src/hermes/README.md", True),
        ("src/hermesx/notes.md", False),
        ("docs/src/hermes/notes.md", False),
    ),
)
def test_generated_hermes_packs_are_exempt_like_the_other_skill_mirrors(
    path: str, exempt: bool
) -> None:
    """ADR-115: a pack copies skills and lib, so its citations are policed at the source."""
    assert _is_exempt_citing_file(path) is exempt


@pytest.mark.parametrize(
    ("path", "exempt"),
    (
        ("evals/ponytail-incumbent/runs/2026-09-23/base.jsonl", True),
        ("evals/security-spike/runs/20260503T182553Z-eaa08f8d/runs.jsonl", True),
        ("evals/ponytail-incumbent/README.md", False),
        ("evals/ponytail-incumbent/reports/2026-09-23-report.md", False),
        ("docs/evals/x/runs/notes.md", False),
        ("evals/security-spike/runs/notes.md", False),
        ("evals/security-spike/runs/20260503T182553Z-eaa08f8d/REPORT.md", False),
    ),
)
def test_only_recorded_eval_runs_are_exempt(path: str, exempt: bool) -> None:
    """Raw eval replies are records; authored eval docs stay policed."""
    assert _is_exempt_citing_file(path) is exempt


@pytest.mark.parametrize(
    ("path", "exempt"),
    (
        ("src/cursor/skills/review/SKILL.md", True),
        ("src/cursor/rules/voice.mdc", True),
        ("src/cursor/lib/github_core/output.py", True),
        ("src/cursor/agents/analyst.md", False),
        ("src/cursor/.cursor-plugin/plugin.json", False),
        ("src/cursor-extras/skills/x.md", False),
    ),
)
def test_cursor_generated_mirrors_are_exempt(path: str, exempt: bool) -> None:
    """The Cursor tree's generated copies are policed once, at their source (ADR-115)."""
    assert _is_exempt_citing_file(path) is exempt


class TestFreshCitationsPass:
    def test_anchored_citation_at_the_right_line_exits_0(
        self, tmp_path: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        root = _repo(tmp_path)
        _add_doc(root, "docs/notes.md", f"See `{TARGET}:3` (`magic_token`) here.\n")

        code, out = _run(root, capsys)

        assert code == 0
        assert "examined 1 citation(s)" in out

    def test_range_citation_containing_the_anchor_exits_0(
        self, tmp_path: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        root = _repo(tmp_path)
        _add_doc(root, "docs/notes.md", f"See `{TARGET}:2-4` (`magic_token`).\n")

        code, _out = _run(root, capsys)

        assert code == 0

    def test_no_anchor_citation_is_checked_for_existence_and_range_only(
        self, tmp_path: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        root = _repo(tmp_path)
        _add_doc(root, "docs/notes.md", f"More context in {TARGET}:2 today.\n")

        code, _out = _run(root, capsys)

        assert code == 0

    def test_anchor_that_is_a_substring_of_the_cited_path_still_counts(
        self, tmp_path: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        # Regression: `util` is a fragment of the cited path's own name, and
        # the first cut excluded any such span from the anchor set (found
        # live on a `model` span against a check_model_pins.py citation).
        # The discriminating direction (CodeRabbit, PR #5338): a stale
        # citation whose ONLY anchor is that fragment must fail; the old
        # exclusion would leave it anchorless and vacuously passing.
        root = _repo(tmp_path)
        _add_doc(root, "docs/notes.md", f"A `util` helper ({TARGET}:2).\n")

        code, out = _run(root, capsys)

        assert code == 1
        assert "'util'" in out

    def test_dotted_prose_anchor_matches_on_its_final_segment(
        self, tmp_path: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        # Prose says `mod.magic_token()` where the file only spells
        # `def magic_token`.
        root = _repo(tmp_path)
        _add_doc(root, "docs/notes.md", f"`mod.magic_token()` collects it ({TARGET}:3).\n")

        code, _out = _run(root, capsys)

        assert code == 0

    def test_heading_with_colon_never_harvests_a_continuation_quote(
        self, tmp_path: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        # Regression (Copilot, PR #5341): the markdown flag reached
        # _context_lines only, so a heading ending in a colon still took
        # the indented body below it as a required continuation quote and
        # failed a valid citation. A heading is a complete unit there too.
        root = _repo(tmp_path)
        doc = f"## About {TARGET}:2:\n\n    magic_token\n"
        _add_doc(root, "docs/notes.md", doc)

        code, out = _run(root, capsys)

        assert code == 0
        assert "examined 1 citation(s)" in out

    def test_indented_continuation_quote_present_in_range_exits_0(
        self, tmp_path: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        root = _repo(tmp_path)
        doc = f"{TARGET}:3-4 (the token helper):\n\n    def magic_token():\n"
        _add_doc(root, "docs/notes.md", doc)

        code, _out = _run(root, capsys)

        assert code == 0


class TestStaleCitationsFail:
    def test_moved_content_fails_and_reports_the_real_line(
        self, tmp_path: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        root = _repo(tmp_path)
        _add_doc(root, "docs/notes.md", f"See `{TARGET}:2` (`magic_token`).\n")

        code, out = _run(root, capsys)

        assert code == 1
        assert "'magic_token' first appears at line 3" in out

    def test_relocation_hint_survives_whitespace_differences(
        self, tmp_path: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        # Spec-validation finding (PR #5338): the hint search matched
        # literally, so a re-spaced anchor produced a finding with no
        # relocated line named. The search reuses _anchor_matches now.
        root = _repo(tmp_path)
        _add_doc(root, "docs/notes.md", f'"PLACEHOLDER  =  0" sits at {TARGET}:4.\n')

        code, out = _run(root, capsys)

        assert code == 1
        assert "first appears at line 2" in out

    def test_relocation_hint_finds_an_anchor_wrapped_across_lines(
        self, tmp_path: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        # Regression (Copilot round 7, PR #5338): the hint searched one
        # line at a time, so an anchor spanning a line break in the cited
        # file produced a finding with no relocated line named. The
        # two-line window pass names it.
        root = _repo(tmp_path)
        doc = f'"PLACEHOLDER = 0 def magic_token():" sits at {TARGET}:5.\n'
        _add_doc(root, "docs/notes.md", doc)

        code, out = _run(root, capsys)

        assert code == 1
        assert "first appears at line 2" in out

    def test_out_of_range_citation_names_the_relocated_line(
        self, tmp_path: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        # Same round: an out-of-range citation returned before anchor
        # extraction, so the exact moved-content case the hint exists to
        # repair got only the file length.
        root = _repo(tmp_path)
        _add_doc(root, "docs/notes.md", f"See `{TARGET}:9` (`magic_token`).\n")

        code, out = _run(root, capsys)

        assert code == 1
        assert "has 5 lines at HEAD; 'magic_token' first appears at line 3" in out

    def test_plain_comment_identifier_anchor_fails_when_absent_from_range(
        self, tmp_path: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        root = _repo(tmp_path)
        _add_doc(root, "docs/notes.py", f"# Matches {TARGET}:2's magic_token derivation\n")

        code, out = _run(root, capsys)

        assert code == 1
        assert "magic_token" in out

    def test_comment_continuation_anchor_still_joins_in_code_files(
        self, tmp_path: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        # The heading boundary is Markdown-only (Copilot, PR #5341): in a
        # code file a hash prefix is a comment, and a wrapped comment
        # sentence still hands its identifier to the citation below, so
        # this stale citation must keep failing on that anchor.
        root = _repo(tmp_path)
        doc = f"# The magic_token helper is defined at\n# {TARGET}:2 in the tree.\n"
        _add_doc(root, "docs/notes.py", doc)

        code, out = _run(root, capsys)

        assert code == 1
        assert "magic_token" in out

    def test_indented_continuation_quote_absent_from_range_fails(
        self, tmp_path: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        root = _repo(tmp_path)
        doc = f"{TARGET}:1-2 (the token helper):\n\n    def magic_token():\n"
        _add_doc(root, "docs/notes.md", doc)

        code, out = _run(root, capsys)

        assert code == 1
        # Composed, not literal: a literal expected-finding string is itself
        # a citation to an untracked path, and the gate flagged this very
        # line when it was first written literally.
        assert f"{'docs/notes.md'}:1" in out

    def test_untracked_file_fails(self, tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
        root = _repo(tmp_path)
        _add_doc(root, "docs/notes.md", f"See {GONE}:1 for details.\n")

        code, out = _run(root, capsys)

        assert code == 1
        assert "not tracked at HEAD" in out

    def test_out_of_range_line_fails(
        self, tmp_path: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        root = _repo(tmp_path)
        _add_doc(root, "docs/notes.md", f"See {TARGET}:999 for details.\n")

        code, out = _run(root, capsys)

        assert code == 1
        assert "has 5 lines at HEAD" in out

    def test_reversed_range_fails(self, tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
        root = _repo(tmp_path)
        _add_doc(root, "docs/notes.md", f"See {TARGET}:4-2 for details.\n")

        code, out = _run(root, capsys)

        assert code == 1
        assert "reversed" in out

    def test_one_bad_citation_among_good_ones_still_fails(
        self, tmp_path: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        root = _repo(tmp_path)
        doc = f"See {TARGET}:3 (`magic_token`) and {GONE}:1 too.\n"
        _add_doc(root, "docs/notes.md", doc)

        code, out = _run(root, capsys)

        assert code == 1
        assert out.count("not tracked at HEAD") == 1

    def test_line_zero_citation_fails_instead_of_slicing_to_empty(
        self, tmp_path: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        # Regression (Copilot, PR #5338): cited_lines[-1:0] is empty, so an
        # anchorless line-zero citation sailed past range validation.
        root = _repo(tmp_path)
        _add_doc(root, "docs/notes.md", f"More context in {TARGET}:0 today.\n")

        code, out = _run(root, capsys)

        assert code == 1
        assert "1-based" in out


class TestCliContract:
    def test_main_exits_2_outside_a_repository(
        self, tmp_path: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        assert checker.main(["--repo-root", str(tmp_path)]) == 2

    def test_git_show_failure_is_exit_2_not_a_finding(
        self,
        tmp_path: Path,
        capsys: pytest.CaptureFixture[str],
        monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        # Regression (Copilot round 7, PR #5338): a mid-run git show
        # failure was reported as a stale-citation finding (exit 1); an
        # operational failure is the documented config-error exit 2.
        root = _repo(tmp_path)
        _add_doc(root, "docs/notes.md", f"See `{TARGET}:2` (`magic_token`).\n")
        import citation_head_state

        def boom(_self: object, path: str) -> list[str]:
            raise citation_head_state.HeadReadError(path)

        monkeypatch.setattr(citation_head_state._HeadFileCache, "lines", boom)

        code, _out = _run(root, capsys)

        assert code == 2

    def test_main_exits_2_when_git_fails_mid_run(
        self, tmp_path: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        # Regression (Copilot round 3, PR #5338): the diff-collection
        # failure branch was untested, so a git failure after the repo
        # check could have silently passed instead of exiting 2.
        root = _repo(tmp_path)

        code = checker.main(["--repo-root", str(root), "--base", "does-not-exist"])

        assert code == 2
        assert "git failed" in capsys.readouterr().err

    def test_main_skips_cleanly_when_no_base_resolves(
        self,
        tmp_path: Path,
        capsys: pytest.CaptureFixture[str],
        monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        root = _repo(tmp_path)
        monkeypatch.setattr(checker, "_resolve_default_base_ref", lambda _root: None)

        code = checker.main(["--repo-root", str(root)])

        assert code == 0
        assert "[SKIP]" in capsys.readouterr().out

    def test_validate_wrapper_returns_false_on_git_failure(
        self,
        tmp_path: Path,
        capsys: pytest.CaptureFixture[str],
        monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        # Spec-validation nit (PR #5338): the boolean wrapper's git-failure
        # branch is the one pre_pr actually calls; pin it directly.
        root = _repo(tmp_path)
        monkeypatch.setattr(checker, "_resolve_default_base_ref", lambda _root: "does-not-exist")

        assert checker.validate_citation_freshness(root) is False

    def test_validate_wrapper_returns_false_on_findings(
        self,
        tmp_path: Path,
        capsys: pytest.CaptureFixture[str],
        monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        root = _repo(tmp_path)
        _add_doc(root, "docs/notes.md", f"See `{TARGET}:2` (`magic_token`).\n")
        monkeypatch.setattr(checker, "_resolve_default_base_ref", lambda _root: "main")

        assert checker.validate_citation_freshness(root) is False

    def test_validate_wrapper_returns_true_when_clean(
        self,
        tmp_path: Path,
        capsys: pytest.CaptureFixture[str],
        monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        root = _repo(tmp_path)
        _add_doc(root, "docs/notes.md", f"See `{TARGET}:3` (`magic_token`).\n")
        monkeypatch.setattr(checker, "_resolve_default_base_ref", lambda _root: "main")

        assert checker.validate_citation_freshness(root) is True


# Line suffixes are joined at runtime so this file carries no literal
# `path:line` citation for the citation-freshness gate to resolve.
_LINE = ":" + "5"


def test_root_move_rewrite_is_not_an_added_line() -> None:
    """Issue #5420: re-spelling the old root as the new root asserts nothing new."""
    import citation_head_state

    old = f"See `.agents/analysis/x.md{_LINE}`."
    new = f"See `.project-toolkit/analysis/x.md{_LINE}`."
    other = f"See `scripts/a.py{_LINE}`."
    removed = {"doc.md": citation_head_state.Counter({old: 1})}
    added = {"doc.md": [(3, new), (4, other)]}

    kept = citation_head_state._drop_root_move_rewrites(added, removed)

    assert kept == {"doc.md": [(4, other)]}


def test_root_move_pairing_is_one_to_one() -> None:
    import citation_head_state

    old = f"`.agents/qa/x.md{_LINE}`"
    new = f"`.project-toolkit/qa/x.md{_LINE}`"
    removed = {"doc.md": citation_head_state.Counter({old: 1})}
    added = {"doc.md": [(1, new), (2, new)]}

    kept = citation_head_state._drop_root_move_rewrites(added, removed)

    assert kept == {"doc.md": [(2, new)]}
