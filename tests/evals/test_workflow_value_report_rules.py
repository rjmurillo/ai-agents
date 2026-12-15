"""Tests for the report rules: coverage, A/A control, gate evidence, discards, token parts.

Each test builds a complete run from the real `protocol.json`, `tasks.json`, and
`splits.json`, then changes one thing.
"""

from __future__ import annotations

import copy
import json
import re
from pathlib import Path
from typing import TYPE_CHECKING

from evals.workflow_value import (
    wv_arms,
    wv_assets,
    wv_fixture,
    wv_judge,
    wv_probes,
    wv_report,
    wv_report_gate,
    wv_report_notes,
    wv_report_tables,
    wv_run,
    wv_score,
)
from evals.workflow_value.wv_types import HarnessError
from tests.require_support import require as verify
from tests.require_support import require_equal as verify_equal

if TYPE_CHECKING:
    from collections.abc import Callable

    import pytest

    from evals.workflow_value.wv_types import Doc, Json

EVAL_DIR = Path(__file__).resolve().parents[2] / "evals" / "workflow_value"
# The tests pin their own band and status, so a new registered band or the freeze does not
# change what they prove.
CFG: Doc = {
    **json.loads((EVAL_DIR / "protocol.json").read_text(encoding="utf-8")),
    "band": {"lo": 0.667, "hi": 1.5, "min_accepted": 5, "count_alpha": 0.001},
    "status": "draft",
}
TASKS: Doc = json.loads((EVAL_DIR / "tasks.json").read_text(encoding="utf-8"))
SPLITS: Doc = json.loads((EVAL_DIR / "splits.json").read_text(encoding="utf-8"))
BAND = wv_score.band_of(CFG)
TOKENS = {"base": 1000, "aa": 1000, "toolkit": 500, "lean": 900}
EXPECTED = len(wv_score.expected_slots(CFG, TASKS))
TAIL = "are filled; 0 of them are void at the attempt limit and count as not accepted."
STAMP = wv_report_notes.Stamp(None, "2026-12-15")
ANCHOR = f"(at {CFG['arm_commit'][:10]}, 2026-12-15)"
JUDGE_FAULTS = 9


def _run(slot: wv_score.Slot, **over: Json) -> Doc:
    run: Doc = {
        "harness": slot[0],
        "arm": slot[1],
        "fixture": slot[2],
        "track": slot[3],
        "rep": slot[4],
        "attempt": 1,
        "run_id": "-".join(map(str, slot)),
        "tokens": TOKENS[slot[1]],
        "accepted": True,
        "void": None,
        "checks": {"deliverable_exists": True},
        "judge": {},
        "rework_items": 0,
        "started_skills": [],
        "skill_calls": [],
        "references": [],
        "elapsed_s": 1.0,
        "cost_usd": None,
        "served_models": [],
        "timed_out": False,
        "isolation_hit": False,
        "judge_fault": None,
        "unsupported_calls": 0,
        "threads": 1,
    }
    run.update(over)
    return run


def _complete() -> list[Doc]:
    return [_run(slot) for slot in wv_score.expected_slots(CFG, TASKS)]


def _render(rows: list[Doc], cfg: Doc | None = None) -> str:
    return wv_report.render(rows, wv_report_notes.with_stamp(cfg or CFG, STAMP), TASKS, {}, SPLITS)


def _section(text: str, heading: str) -> str:
    return text.split(heading, 1)[1].split("\n## ", 1)[0]


def _line(text: str, start: str) -> str:
    return next(line for line in text.splitlines() if line.startswith(start))


def test_band_has_the_floor_of_the_protocol_and_is_built_in_one_place() -> None:
    verify_equal(BAND, wv_score.Band(0.667, 1.5, 5))
    sources = [
        (EVAL_DIR / name).read_text(encoding="utf-8")
        for name in (
            "wv_report.py",
            "wv_report_tables.py",
            "wv_report_gate.py",
            "wv_report_notes.py",
        )
    ]
    verify_equal(sum(text.count("Band(") for text in sources), 0)
    verify(not hasattr(wv_report_gate, "band_of"), "the report builds no band of its own")


def test_complete_run_states_coverage_and_the_gate_reads() -> None:
    text = _render(_complete())
    verify(
        f"Coverage: {EXPECTED} of {EXPECTED} expected slots {TAIL}" in text,
        _line(text, "Coverage"),
    )
    verify("Missing slots" not in text, "a complete run lists no missing slot")
    verify("Release gate: met." in text, _line(text, "Release gate"))


def test_incomplete_run_lists_the_missing_slot_and_the_gate_has_no_reading() -> None:
    rows = _complete()
    gone = rows.pop(0)
    text = _render(rows)
    verify(f"Coverage: {EXPECTED - 1} of {EXPECTED} expected slots {TAIL}" in text)
    slot = f"- {gone['harness']} / {gone['arm']} / {gone['fixture']} / {gone['track']} / rep 1"
    verify(slot in text, text[:600])
    verify_equal(_line(text, "Release gate"), "Release gate: no reading: the run is not complete.")


def test_missing_slots_are_capped_at_twenty() -> None:
    rows = _complete()[40:]
    text = _render(rows)
    verify(f"Missing slots, 20 of 40 shown. {ANCHOR}" in text, text[:900])
    verify_equal(sum(1 for line in text.splitlines() if line.startswith("- claude / aa /")), 20)


def test_counts_in_prose_carry_the_arm_commit_or_a_date() -> None:
    rows = _complete()
    rows[0] = _run(wv_score.expected_slots(CFG, TASKS)[0], attempt=1, void="setup failed: x")
    rows.append({**rows[0], "attempt": 2, "void": None})
    text = _render(rows)
    for start in ("Coverage:", "Discarded attempts:", "Attempts by void cause:"):
        verify(ANCHOR in _line(text, start), _line(text, start))
    bare = {key: value for key, value in CFG.items() if key != "arm_commit"}
    dated = _render(rows, bare)
    verify(re.search(r"\d{4}-\d{2}-\d{2}", _line(dated, "Coverage:")) is not None)


def test_aa_control_holds_when_every_registered_track_ties() -> None:
    text = _render(_complete())
    heading = "### A/A control: holds"
    verify_equal(text.count(heading), len(CFG["harnesses"]))
    verify("OUTSIDE" not in text)


def test_aa_control_outside_band_names_the_reason_and_marks_the_track() -> None:
    rows = [
        {**r, "tokens": 3000}
        if (r["harness"], r["arm"], r["track"]) == ("claude", "aa", "review-pr")
        else r
        for r in _complete()
    ]
    text = _render(rows)
    claude = _section(text, "## claude: model").split("## codex:")[0]
    verify("### A/A control: does not hold (outside band)" in claude)
    verify("| review-pr | 50,000 / 50 = 1,000 | 150,000 / 50 = 3,000 | 3.000 | outside |" in claude)
    verify("### A/A control: holds" in _section(text, "## codex: model"))


def test_aa_control_lists_a_track_with_no_a_a_runs_as_not_run() -> None:
    rows = [r for r in _complete() if (r["arm"], r["track"]) != ("aa", "plan-feature")]
    text = _render(rows)
    codex = _section(text, "## codex: model")
    verify("### A/A control: does not hold (not run)" in codex)
    verify("| plan-feature | 50,000 / 50 = 1,000 | not run | n/a | not run |" in codex)
    verify_equal(_line(text, "Release gate").startswith("Release gate: no reading"), expected=True)


def test_aa_table_lists_a_registered_track_with_no_runs_as_not_run() -> None:
    costs = wv_score.track_costs([_run(("claude", "base", "f1", "t1", 1))])
    cells = wv_report_gate.cells_of(costs, {"claude": ["base", "aa"]}, BAND, ["t1", "t2"])
    text = wv_report.aa_table(cells, "claude")
    verify_equal(cells.aa["claude"]["missing"], ["t1", "t2"])
    rows = [[c.strip() for c in line.strip("|").split("|")] for line in text.splitlines()[2:]]
    verify_equal(rows[0], ["t1", "1,000 / 1 = 1,000", "not run", "n/a", "not run"])
    verify_equal(rows[1], ["t2", "not run", "not run", "n/a", "not run"])


def test_aa_control_names_the_tracks_with_no_reading() -> None:
    rows = [
        {**r, "accepted": False}
        if r["harness"] == "claude" and r["track"] == "plan-feature" and r["arm"] in {"aa", "base"}
        else r
        for r in _complete()
    ]
    claude = _section(_render(rows), "## claude: model").split("## codex:")[0]
    verify("### A/A control: holds; no reading on plan-feature" in claude)
    verify("| no quotient | no reading: accepted 0 against base 0, floor 5 |" in claude)


def test_gate_line_lists_each_judgment_track_and_the_second_raters_reading() -> None:
    text = _render(_complete())
    gate = _line(text, "Release gate")
    verify("The `judgment` tracks by harness:" in gate, gate)
    for track in ("review-pr", "respond-review-comments", "triage-pr-comments"):
        verify(f"{track} wins" in gate, gate)
    verify("claude (lean" not in gate)
    verify(
        "Under the second rater's tags the `judgment` reading is claude wins; codex wins." in gate,
        gate,
    )


def test_gate_line_shows_the_lean_arm_where_it_ran() -> None:
    gate = _line(_render(_complete()), "Release gate")
    verify("review-pr (lean) ties" in gate, gate)
    no_lean = copy.deepcopy(CFG)
    no_lean["harnesses"]["claude"]["arms"].remove("lean")
    rows = [r for r in _complete() if r["arm"] != "lean"]
    plain = _line(_render(rows, no_lean), "Release gate")
    verify("Release gate: met." in plain, plain)
    verify("(lean)" not in plain, plain)


def test_gate_line_second_rater_reading_can_differ_from_the_registered_one() -> None:
    rows = [
        {**r, "tokens": 3000}
        if (r["harness"], r["arm"], r["track"]) == ("claude", "toolkit", "plan-feature")
        else r
        for r in _complete()
    ]
    gate = _line(_render(rows), "Release gate")
    verify("The toolkit arm wins on `judgment` tasks on claude, codex." in gate, gate)
    verify("the `judgment` reading is claude ties; codex wins." in gate, gate)


def test_discarded_attempts_are_listed_with_tokens_and_void_causes() -> None:
    rows = _complete()
    slot = wv_score.expected_slots(CFG, TASKS)[0]
    first = _run(slot, void="setup failed: no sandbox", tokens=700)
    second = _run(slot, void="foreign model: gpt-x", tokens=None, attempt=2)
    third = _run(slot, attempt=3)
    rows = [first, second, third, *rows[1:]]
    text = _render(rows)
    section = _section(text, "## Discarded attempts")
    verify(f"Discarded attempts: 2 of {len(rows)} attempts, 700 tokens." in section, section)
    verify("Attempts by void cause: foreign model x1; setup failed x1." in section, section)
    verify(f"| {slot[0]} | {slot[1]} | {slot[3]} | 2 | 700 |" in section, section)
    verify_equal(wv_score.track_costs(rows)[slot[0], slot[1], slot[3]].tokens_low, 50 * 1000)


def test_no_discarded_attempt_gives_one_line_and_no_table() -> None:
    section = _section(_render(_complete()), "## Discarded attempts")
    verify(f"Discarded attempts: 0 of {EXPECTED} attempts, 0 tokens." in section)
    verify("|" not in section)


def test_token_breakdown_sums_each_part_per_harness_and_arm() -> None:
    rows = [
        _run(("claude", "base", "f1", "t1", 1), token_parts={"input": 10, "output": 5}),
        _run(("claude", "base", "f1", "t1", 2), token_parts={"input": 20, "cache_read": 7}),
        _run(("claude", "toolkit", "f1", "t1", 1)),
    ]
    lines = wv_report_tables.parts_table(rows).splitlines()
    verify_equal(
        lines[0], "| Harness | Arm | Scored runs with parts | cache_read | input | output |"
    )
    verify_equal(lines[2], "| claude | base | 2 | 7 | 30 | 5 |")
    verify_equal(len(lines), 3)
    verify_equal(wv_report_tables.parts_table([_run(("claude", "base", "f1", "t1", 1))]), "")


def test_report_holds_the_token_breakdown_section_only_with_parts() -> None:
    rows = _complete()
    verify("## Token breakdown" not in _render(rows))
    rows[0] = {**rows[0], "token_parts": {"input": 4}}
    verify("## Token breakdown" in _render(rows))


def test_dollar_reading_that_differs_from_tokens_is_named() -> None:
    def cell(accepted: int, tokens: int, dollars: float) -> wv_score.TrackCost:
        return wv_score.TrackCost(5, accepted, tokens, tokens, 0, dollars, 0, 0, 0.0)

    costs = {
        ("claude", "base", "t1"): cell(5, 1000, 10.0),
        ("claude", "toolkit", "t1"): cell(5, 1000, 4.0),
        ("claude", "base", "t2"): cell(5, 1000, 10.0),
        ("claude", "toolkit", "t2"): cell(5, 400, 4.0),
    }
    cells = wv_report_gate.cells_of(costs, {"claude": ["base", "toolkit"]}, BAND, ["t1", "t2"])
    lines = wv_report_notes.dollar_lines(cells, "claude")
    line = (
        "Dollar reading differs from the token reading on claude / toolkit / t1: "
        "tokens ties (ratio 1.000), dollars wins (ratio 0.400)."
    )
    verify_equal(
        lines,
        [line],
    )
    verify_equal(wv_report_notes.dollar_lines(cells, "codex"), [])


def test_report_prints_the_dollar_line_under_the_track_table() -> None:
    rows = [
        {**r, "cost_usd": 1.0 if r["arm"] != "toolkit" else 0.2}
        if r["harness"] == "claude" and r["track"] == "review-pr"
        else r
        for r in _complete()
    ]
    rows = [
        {**r, "tokens": 1000} if r["arm"] == "toolkit" and r["track"] == "review-pr" else r
        for r in rows
    ]
    text = _render(rows)
    verify("Dollar reading differs from the token reading on claude / toolkit / review-pr:" in text)


def test_validity_table_skips_the_no_deliverable_judge_fault(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(wv_judge, "NO_DELIVERABLE", "gone")
    slot = ("claude", "base", "f1", "t1", 1)

    def faults(fault: str) -> str:
        rows = [_run(slot, judge_fault=fault)]
        table = wv_report_tables.validity_table(rows, wv_report_gate.scored_rows(rows))
        cells = [cell.strip() for cell in table.splitlines()[2].strip("|").split("|")]
        return cells[JUDGE_FAULTS]

    verify_equal(faults("gone"), "0")
    verify_equal(faults("no deliverable"), "1")


PROBE_CFG: Doc = {
    "arm_commit": "c0ffee",
    "lean_digest": "digest-1",
    "timeout_s": 5,
    "harnesses": {"claude": {"model": "m", "effort": "high", "arms": ["base", "toolkit", "aa"]}},
}


def test_chain_prompt_uses_the_plugin_name_of_the_assets(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(wv_assets, "PLUGIN", "other-plugin")
    verify_equal(wv_probes.chain_prompt("ship", {}), "/other-plugin:ship")
    verify_equal(
        wv_probes.chain_prompt("build", {"plan": {"request": "x"}}), "/other-plugin:build x"
    )


def test_new_folder_never_reuses_an_existing_folder(tmp_path: Path) -> None:
    (tmp_path / "overhead-a").mkdir()
    (tmp_path / "overhead-a" / "stream.jsonl").write_text("old", encoding="utf-8")
    first = wv_probes.new_folder(tmp_path, "overhead-a")
    second = wv_probes.new_folder(tmp_path, "overhead-a")
    verify_equal((first.name, second.name), ("overhead-a-2", "overhead-a-3"))
    verify_equal((tmp_path / "overhead-a" / "stream.jsonl").read_text(encoding="utf-8"), "old")
    verify_equal(wv_probes.new_folder(tmp_path, "fresh").name, "fresh")


class Calls:
    """What the patched setup of `wv_probes.main` saw."""

    def __init__(self) -> None:
        self.hidden: list[Path] = []
        self.built: Doc = {}


def _patch_setup(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> Calls:
    calls = Calls()
    assets = wv_arms.Assets("c0", tmp_path, None, None, "/opt/py", tmp_path)

    def build(_repo: Path, commit: str, cache: Path, **kwargs: str | None) -> wv_arms.Assets:
        calls.built = {"commit": commit, "cache": cache, **kwargs}
        return assets

    monkeypatch.setattr(wv_arms, "check_hidden", calls.hidden.extend)
    monkeypatch.setattr(wv_arms, "provider", lambda: None)
    monkeypatch.setattr(wv_arms, "build_assets", build)
    return calls


def _argv(tmp_path: Path, out: Path, cache: Path) -> list[str]:
    protocol = tmp_path / "protocol.json"
    protocol.write_text(json.dumps(PROBE_CFG), encoding="utf-8")
    return [
        "overhead",
        "--protocol",
        str(protocol),
        "--out",
        str(out),
        "--cache",
        str(cache),
        "--reps",
        "1",
        "--workers",
        "1",
    ]


def _fake_probe(fail: dict[str, Exception]) -> Callable[..., Doc]:
    def probe(job: wv_probes.Probe, _cfg: Doc, _assets: wv_arms.Assets, out: Path) -> Doc:
        if job.arm in fail:
            raise fail[job.arm]
        folder = wv_probes.new_folder(out, job.label)
        row: Doc = {"label": job.label, "arm": job.arm, "prompt_tokens": 7}
        (folder / "row.json").write_text(json.dumps(row), encoding="utf-8")
        return row

    return probe


def test_main_checks_resolved_paths_and_passes_the_lean_digest(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    calls = _patch_setup(monkeypatch, tmp_path)
    monkeypatch.setattr(wv_probes, "probe_once", _fake_probe({}))
    out = tmp_path / "x" / ".." / "out"
    verify_equal(wv_probes.main(_argv(tmp_path, out, tmp_path / "cache")), 0)
    verify_equal(calls.hidden[1:], [(tmp_path / "out").resolve(), (tmp_path / "cache").resolve()])
    verify_equal(calls.built["lean_digest"], "digest-1")
    verify_equal(calls.built["cache"], (tmp_path / "cache").resolve())


def test_main_refuses_a_path_the_jail_does_not_hide(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _patch_setup(monkeypatch, tmp_path)

    def refuse(_paths: list[Path]) -> None:
        msg = "not under the hidden home"
        raise HarnessError(msg)

    monkeypatch.setattr(wv_arms, "check_hidden", refuse)
    verify_equal(wv_probes.main(_argv(tmp_path, tmp_path / "out", tmp_path / "cache")), 2)
    verify_equal((tmp_path / "out").exists(), expected=False)


def test_main_writes_an_error_row_and_runs_the_other_probes(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _patch_setup(monkeypatch, tmp_path)
    for error in (HarnessError("h"), OSError("o"), ValueError("v"), KeyError("k")):
        out = tmp_path / type(error).__name__
        monkeypatch.setattr(wv_probes, "probe_once", _fake_probe({"toolkit": error}))
        verify_equal(wv_probes.main(_argv(tmp_path, out, tmp_path / "cache")), 1)
        rows = [
            json.loads(line)
            for line in (out / "overhead.jsonl").read_text(encoding="utf-8").splitlines()
        ]
        by_arm = {row["arm"]: row for row in rows}
        verify_equal(sorted(by_arm), ["base", "toolkit"])
        verify("error" in by_arm["toolkit"], by_arm["toolkit"])
        verify(type(error).__name__ in by_arm["toolkit"]["error"], by_arm["toolkit"])
        verify_equal(by_arm["base"]["prompt_tokens"], 7)


def test_probe_once_takes_a_new_folder_when_the_label_folder_exists(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    def materialize(_fixture: Doc, _variant: str, root: Path) -> wv_fixture.Sandbox:
        (root / "work").mkdir(parents=True)
        return wv_fixture.Sandbox(
            root, root / "work", root / "r.git", root / "s", "c" * 40, "d" * 40
        )

    def execute(
        _launch: wv_arms.Launch, _cwd: Path, _timeout: float, folder: Path
    ) -> tuple[int, bool, float]:
        (folder / "stream.jsonl").write_text("", encoding="utf-8")
        return 0, False, 1.0

    monkeypatch.setattr(wv_fixture, "materialize", materialize)
    monkeypatch.setattr(wv_fixture, "ssh_command", lambda _root: "ssh")
    monkeypatch.setattr(wv_arms, "write_gh_launcher", lambda _root, _python: None)
    monkeypatch.setattr(wv_arms, "launch", lambda *_args: wv_arms.Launch(["cli"], {}, None, "/p"))
    monkeypatch.setattr(wv_arms, "jail_binds", lambda _assets, _arm: [])
    monkeypatch.setattr(wv_arms, "jail", lambda inner, _root, _binds: inner)
    monkeypatch.setattr(wv_run, "execute", execute)
    monkeypatch.setattr(wv_run, "arm_asserts", lambda *_args: {})
    old = tmp_path / "out" / "probe-a"
    old.mkdir(parents=True)
    (old / "keep.txt").write_text("old", encoding="utf-8")
    job = wv_probes.Probe("claude", "base", "probe-a", "p", {"name": "m"}, "review")
    assets = wv_arms.Assets("c0", tmp_path, None, None, "/opt/py", tmp_path)
    row = wv_probes.probe_once(job, PROBE_CFG, assets, tmp_path / "out")
    verify_equal(row["folder"], "probe-a-2")
    verify_equal((old / "keep.txt").read_text(encoding="utf-8"), "old")
    verify_equal((tmp_path / "out" / "probe-a-2" / "row.json").is_file(), expected=True)
