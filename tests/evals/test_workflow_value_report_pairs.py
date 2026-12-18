"""Tests for the registered pairs in the report (ADR-132 rules 2.2, 2.3, 2.5).

The protocol registers per harness the pairs that get a verdict. The report prints each
one with the gated reading, the judged reading under the advisory label, and the limit.
"""

from __future__ import annotations

import copy

from evals.workflow_value import wv_report, wv_report_cells, wv_report_notes, wv_score
from tests.evals.workflow_value_report_rules_support import (
    CFG,
    STAMP,
    TASKS,
    _complete,
    _render,
    _section,
)
from tests.require_support import require as verify
from tests.require_support import require_equal as verify_equal

ADVISORY = "Advisory: not part of the gated signal"
HEADING = "## Verdict per registered pair"
LEAN_PAIR = CFG["pairs"]["claude"][2]
LEAN_LIMIT = LEAN_PAIR["limit"]
TRACKS = sorted(TASKS["tracks"])


def _pair_section(text: str) -> str:
    return _section(text, HEADING)


def _under(section: str, heading: str) -> str:
    return section.split(heading, 1)[1].split("\n### ", 1)[0]


def test_each_registered_pair_prints_gated_and_advisory_readings() -> None:
    section = _pair_section(_render(_complete()))
    for harness, held in CFG["pairs"].items():
        for entry in held:
            heading = f"### {harness}: {entry['arm']} against {entry['reference']}"
            verify(heading in section, heading)
    toolkit = _under(section, "### claude: toolkit against base")
    rows = [line for line in toolkit.splitlines() if line.startswith("| review-pr")]
    verify_equal(len(rows), 1)
    verify(ADVISORY in toolkit, toolkit[:300])
    verify("wins (ratio 0.500)" in rows[0], rows[0])
    verify("judged accepted" in rows[0], rows[0])


def test_the_lean_against_toolkit_pair_reads_the_arms_of_the_pair() -> None:
    section = _pair_section(_render(_complete()))
    lean = _under(section, "### claude: lean against toolkit")
    row = next(line for line in lean.splitlines() if line.startswith("| review-pr"))
    # 900 tokens per run against 500 per run: the lean arm loses to the toolkit arm.
    verify("loses (ratio 1.800)" in row, row)


def test_the_limit_text_prints_only_for_a_pair_that_has_one() -> None:
    section = _pair_section(_render(_complete()))
    verify(f"Limit: {LEAN_LIMIT}" in _under(section, "### claude: lean against toolkit"))
    verify_equal(section.count("Limit: "), 1)
    verify("Limit:" not in _under(section, "### claude: toolkit against base"), section[:200])


def test_a_failed_aa_control_withholds_the_pair_verdicts_of_that_harness() -> None:
    rows = [
        {**r, "tokens": 3000}
        if (r["harness"], r["arm"], r["track"]) == ("claude", "aa", "review-pr")
        else r
        for r in _complete()
    ]
    section = _pair_section(_render(rows))
    claude = section.split("### codex:", 1)[0]
    row = next(
        line for line in _under(claude, "### claude: lean against toolkit").splitlines()
        if line.startswith("| review-pr")
    )  # fmt: skip
    verify("no reading" in row and "the A/A control does not hold" in row, row)
    verify("wins" not in row and "loses" not in row, row)
    codex = _under(section.split("### codex:", 1)[1], " toolkit against base")
    codex_row = next(line for line in codex.splitlines() if line.startswith("| review-pr"))
    verify("wins" in codex_row, codex_row)


def test_a_track_whose_aa_cell_has_no_reading_gets_no_pair_verdict() -> None:
    rows = [r for r in _complete() if (r["arm"], r["track"]) != ("aa", "plan-feature")]
    section = _pair_section(_render(rows))
    codex = _under(section, "### codex: toolkit against base")
    row = next(line for line in codex.splitlines() if line.startswith("| plan-feature"))
    verify("no verdict: the A/A control does not hold" in row, row)


def test_a_protocol_with_no_pairs_prints_no_pair_section() -> None:
    bare = {key: value for key, value in CFG.items() if key != "pairs"}
    text = _render(_complete(), bare)
    verify(HEADING not in text and "Limit: " not in text, "no pair section")
    parts = wv_report.render_parts(
        _complete(), wv_report_notes.with_stamp(bare, STAMP), TASKS, {}, None
    )
    verify(all(HEADING not in body for body in parts.values()), "no pair section in any part")
    verify(HEADING in _render(_complete()), "the registered protocol prints the section")


def test_the_pair_section_sits_in_report_md_and_leaves_the_track_tables() -> None:
    parts = wv_report.render_parts(
        _complete(), wv_report_notes.with_stamp(CFG, STAMP), TASKS, {}, None
    )
    verify(HEADING in parts["report.md"], "report.md holds the pairs")
    verify("### toolkit against base" in parts["report.md"], "the track tables stay")
    verify(all(HEADING not in body for name, body in parts.items() if name != "report.md"))


def _gated_cost(tokens: int) -> wv_score.TrackCost:
    return wv_score.TrackCost(1, 1, tokens, tokens, 0, None, 0, 0, 0.0)._replace(
        acceptance=wv_score.GATED
    )


def _lean_against_toolkit(tokens: int, band: wv_score.Band) -> str:
    """Return the verdict of the registered lean pair for `tokens` against a 1000 reference.

    Returns:
        The verdict of the lean pair.

    Raises:
        AssertionError: When the protocol registers no pairs.
    """
    cfg = copy.deepcopy(CFG) | {"pairs": {"claude": CFG["pairs"]["claude"][2:]}}
    costs = {
        ("claude", "lean", "t1"): _gated_cost(tokens),
        ("claude", "toolkit", "t1"): _gated_cost(1000),
    }
    cells = wv_report_cells.cells_of(
        costs, {"claude": ["base", "toolkit", "lean"]}, band, wv_report_cells.Scope(["t1"])
    )
    holds = {"holds": True, "no_reading": [], "readings": {"t1": 0}, "missing": []}
    held = wv_report_cells.pair_evidence(cfg, cells._replace(aa={"claude": holds}), ["t1"])
    if held is None:
        msg = "the protocol registers pairs"
        raise AssertionError(msg)
    return held.gated["claude", "lean", "toolkit", "t1"].verdict


def test_pair_edges_use_the_exact_ratio_of_the_base_reading() -> None:
    band = wv_score.Band(0.667, 1.5, min_accepted=1)
    # Both edges are inclusive and exact: 1500 / 1000 is hi, and 667 / 1000 is lo.
    cases = [
        (1500, wv_score.LOSES),
        (1499, wv_score.TIES),
        (667, wv_score.WINS),
        (668, wv_score.TIES),
    ]
    for tokens, verdict in cases:
        verify_equal(_lean_against_toolkit(tokens, band), verdict)
        arm, ref = _gated_cost(tokens), _gated_cost(1000)
        verify_equal(wv_score.read_pair(arm, ref, band, wv_score.GATED).verdict, verdict)
