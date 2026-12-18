"""Pin the facts of the release gate line for each branch of the gate.

`workflow_value_gate_branches.json` holds, per branch, the synthetic run (the
tokens per cell, the arms, the second rater variant) and the facts that the
gate line states for it: the gate state and its reason, the arm, the harnesses
with a `judgment` win, a `judgment` loss, or a `procedure` win, the
weak-evidence flag, every track reading (harness, arm, track, verdict, ratio),
and the reading of the second rater. The facts come from the code of commit
`110cf2e144` (2026-12-15), over the synthetic rows that `build_rows` writes.
The real run exercises one branch only: no win anywhere.

The test parses the new gate line and compares the facts, so a swap of two
harness names, a reading tied to the wrong arm, or a dropped reading fails.
"""

from __future__ import annotations

import json
import re
from operator import itemgetter
from pathlib import Path
from typing import TYPE_CHECKING, NamedTuple

import pytest

from evals.workflow_value import wv_report_gate, wv_score
from tests.evals.workflow_value_support import registered, report_row
from tests.require_support import require as verify
from tests.require_support import require_equal as verify_equal

if TYPE_CHECKING:
    from evals.workflow_value import wv_splits_gate
    from evals.workflow_value.wv_types import Doc

GOLDEN = Path(__file__).with_name("workflow_value_gate_branches.json")
VERB = r"(wins|ties|loses|no reading)"
TOKENS = {"win": 300, "tie": 1000, "lose": 2000, "hard": 5000}
SENTENCE = r" The `judgment` tracks of the (toolkit|lean) arm(?: on ([^:]+))?: ([^.]+)\."
SECOND = r" Under the second rater's tags the `judgment` reading is (.+)\.$"
WEAK = " That is weak evidence, because the base model absorbs that value."
GRADE = " A `judgment` win is the release-grade evidence."


class Branch(NamedTuple):
    """One synthetic run, as the golden file states it.

    `cells` lists (harness, arm, tracks, mode): the mode sets the tokens of the
    arm on those tracks, and `dead` leaves every arm of the cell with no
    accepted outcome. `arms` names the arms of each harness. `splits` picks the
    variant of the second rater. `drop` leaves out all rows of (harness, arm).
    """

    cells: list[tuple[str, str, list[str], str]]
    arms: dict[str, list[str]]
    splits: str
    drop: list[str] | None


def _doc() -> Doc:
    doc: Doc = json.loads(GOLDEN.read_text(encoding="utf-8"))
    return doc


def _golden() -> Doc:
    branches: Doc = _doc()["branches"]
    return {name: entry["facts"] for name, entry in branches.items()}


def branch_of(name: str) -> Branch:
    """Read one branch from the golden file.

    Returns:
        The synthetic run of `name`.
    """
    entry = _doc()["branches"][name]
    return Branch(entry["cells"], entry["arms"], entry["splits"], entry["drop"])


def protocol_of(arms: dict[str, list[str]]) -> Doc:
    """Copy the protocol as a draft with 6 reps and the arms of `arms`.

    Returns:
        The protocol document.
    """
    cfg = registered("protocol.json")
    cfg.update(status="draft", reps=6)
    registered_harnesses = cfg["harnesses"]
    lean = registered_harnesses["claude"]["expect"]["lean"]
    harnesses = {
        name: {
            **registered_harnesses[name],
            "arms": list(arms[name]),
            "expect": {
                arm: registered_harnesses[name]["expect"].get(arm, lean) for arm in arms[name]
            },
        }
        for name in arms
    }
    return {**cfg, "harnesses": harnesses}


def splits_of(variant: str) -> Doc:
    """Copy the registered splits and change the ratings of the second rater.

    `flip` rates babysit-pr as `judgment` and review-pr as `procedure`.
    `procedure` rates every task as `procedure`.

    Returns:
        The splits document.
    """
    flips = {"babysit-pr": "judgment", "review-pr": "procedure"} if variant == "flip" else {}
    splits = registered("splits.json")
    splits["task_tags"] = {
        key: {
            **entry,
            "second_rating": "procedure"
            if variant == "procedure"
            else flips.get(key.split("/")[0], entry["second_rating"]),
        }
        for key, entry in splits["task_tags"].items()
    }
    return splits


def build_rows(branch: Branch, cfg: Doc, tasks: Doc) -> list[Doc]:
    """Write one row per expected slot, with the tokens that the cells of `branch` state.

    Returns:
        The rows. A `dead` cell has no accepted outcome on any arm.
    """
    cells = {
        (harness, arm, track): mode
        for harness, arm, tracks, mode in branch.cells
        for track in tracks
    }
    rows = []
    for slot in wv_score.expected_slots(cfg, tasks):
        harness, arm, track = slot[0], slot[1], slot[3]
        if branch.drop == [harness, arm]:
            continue
        mode = "tie" if arm == "base" else cells.get((harness, arm, track), "tie")
        dead = cells.get((harness, "*", track)) == "dead"
        rows.append(report_row(slot, **({"accepted": False} if dead else {"tokens": TOKENS[mode]})))
    return rows


def _verdicts(body: str) -> list[tuple[str, str]]:
    """Split `track verdict, track verdict` into pairs.

    Returns:
        (name, verdict) pairs. `none` gives no pair.
    """
    parts = [re.fullmatch(rf"(.+?) {VERB}", part) for part in body.split(", ") if part != "none"]
    pairs = [(m.group(1), m.group(2)) for m in parts if m]
    verify(len(pairs) == len(parts), f"unreadable readings: {body}")
    return pairs


def _head(line: str) -> tuple[Doc, str]:
    """Read the state, the reason, the arm, and the win and loss lists from the head.

    Returns:
        The head facts and the rest of the line, from the evidence sentences.
    """
    facts: Doc = {"state": "", "reason": "", "arm": "", "judgment_win": [], "judgment_loss": []}
    facts.update(procedure_win=[], weak=False, readings=[], second=[])
    if line.startswith("Release gate: no reading"):
        facts.update(
            state="no reading", reason="incomplete" if "not complete" in line else "control"
        )
        return facts, ""
    state = re.match(r"Release gate: (met|not met)\. ", line)
    verify(state is not None, line)
    rest = line[state.end() :] if state else ""
    facts["state"] = state.group(1) if state else ""
    win = re.match(r"The (\w+) arm wins on `judgment` tasks on ([^.]+)\.", rest)
    only = re.match(r"The only wins of the (\w+) arm are `procedure` wins \(([^)]+)\)\.", rest)
    none = re.match(r"The (\w+) arm wins on neither `judgment` nor `procedure` tasks\.", rest)
    unread = re.match(r"The `judgment` cells gave no reading on any harness\.", rest)
    head = win or only or none or unread
    verify(head is not None, rest)
    if win:
        facts.update(arm=win.group(1), judgment_win=win.group(2).split(", "))
    if only:
        facts.update(arm=only.group(1), procedure_win=only.group(2).split(", "))
    if none:
        facts.update(arm=none.group(1), reason="no win")
    if unread:
        facts["reason"] = "unread"
    rest = rest[head.end() :] if head else ""
    loss = re.match(r" It loses on `judgment` tasks on ([^.]+)\.", rest)
    if loss:
        facts["judgment_loss"] = loss.group(1).split(", ")
        rest = rest[loss.end() :]
    facts["weak"] = rest.startswith(WEAK)
    return facts, rest.removeprefix(WEAK).removeprefix(GRADE)


def gate_facts(line: str, extra: wv_splits_gate.GateExtra) -> Doc:
    """Parse the facts of a gate line, and read each ratio from `extra`.

    Returns:
        The facts, as lists of plain values.
    """
    facts, rest = _head(line.removesuffix(SOURCE))
    if not rest:
        return facts
    tail = re.search(SECOND, rest)
    verify(tail is not None, rest)
    sources = {"toolkit": extra.tracks, "lean": extra.lean}
    facts["readings"] = [
        [harness, arm, track, verdict, sources[arm][harness][track].ratio]
        for arm, harness, body in re.findall(SENTENCE, rest)
        for track, verdict in _verdicts(body)
    ]
    second = _verdicts(tail.group(1).replace("; ", ", ")) if tail else []
    facts["second"] = [[h, verdict, extra.second[h].ratio] for h, verdict in second]
    facts["readings"].sort(key=itemgetter(0, 1, 2, 3))
    facts["second"].sort(key=itemgetter(0, 1))
    return facts


def line_and_extra(name: str) -> tuple[str, wv_splits_gate.GateExtra]:
    """Run the gate over the synthetic rows of one branch.

    Returns:
        The gate line and the evidence that it lists.
    """
    branch, tasks = branch_of(name), registered("tasks.json")
    cfg, splits = protocol_of(branch.arms), splits_of(branch.splits)
    rows = build_rows(branch, cfg, tasks)
    harnesses = wv_report_gate.harness_arms(cfg)
    band = wv_score.band_of(cfg)
    costs = wv_score.track_costs(rows, wv_score.GATED)
    controls = wv_report_gate.aa_controls(costs, harnesses, sorted(tasks["tracks"]), band)
    extra = wv_report_gate.gate_extra(rows, harnesses, splits, band, controls)
    return wv_report_gate.release_gate_line(rows, cfg, tasks, splits), extra


SOURCE = (
    " Source of the gate: the brief for the runs. Owner: the owner of the release decision"
    " (ADR-132 rule 7), who decides the release."
)


@pytest.mark.parametrize("name", sorted(_golden()))
def test_a_gate_line_with_evidence_names_its_source_and_owner(name: str) -> None:
    line, _extra = line_and_extra(name)
    facts = _golden()[name]
    verify_equal(line.endswith(SOURCE), facts["state"] != "no reading")
    verify_equal(line.count("Source of the gate"), int(facts["state"] != "no reading"))


@pytest.mark.parametrize("name", sorted(_golden()))
def test_the_gate_line_states_the_facts_of_the_code_that_scored_the_run(name: str) -> None:
    line, extra = line_and_extra(name)
    verify_equal(gate_facts(line, extra), _golden()[name])


def test_the_golden_file_covers_every_state_and_reason_of_the_gate() -> None:
    golden = _golden().values()
    seen = {(facts["state"], facts["reason"]) for facts in golden}
    for wanted in (("met", ""), ("not met", "no win"), ("not met", "unread")):
        verify(wanted in seen, f"no branch with {wanted}")
    for wanted in (("no reading", "control"), ("no reading", "incomplete")):
        verify(wanted in seen, f"no branch with {wanted}")
    verify(any(facts["weak"] for facts in golden), "no procedure-only win")
    verify(any(facts["judgment_loss"] for facts in golden), "no judgment loss")
    verify(any(r[1] == "lean" for facts in golden for r in facts["readings"]), "no lean reading")


def test_a_swap_of_two_harness_names_changes_the_facts() -> None:
    name = "lean_on_both_harnesses"
    line, extra = line_and_extra(name)
    swapped = line.replace("claude", "@").replace("codex", "claude").replace("@", "codex")
    verify(swapped != line, line)
    verify(gate_facts(swapped, extra) != _golden()[name], swapped)
