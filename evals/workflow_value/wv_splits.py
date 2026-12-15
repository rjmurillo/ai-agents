"""Two more readings of the scored runs, registered in splits.json. Pure functions, no I/O.

Tag split. Each scored task (track and fixture) carries one registered tag:

  procedure   the toolkit restates a codifiable best practice that the base
              model can already follow
  judgment    the toolkit supplies when, why, or which: a selection or a
              decision in context

The verdict rule of wv_score runs on the tag in place of the track. A toolkit
win on procedure tasks is weak evidence for a release, because the base model
absorbs that value. A win on judgment tasks is the release-grade evidence.

Correction types. An unattended run cannot measure human minutes, so the
registered proxy counts the corrections that a human owes after each run:

  approval-only                  the run is accepted; one per run
  procedure-fix                  one per failed item that the frozen mapping
                                 gives this type
  technical-or-system-decision   one per failed item that the frozen mapping
                                 gives this type
  unclassified                   the run is void, or it is not accepted and
                                 has no failed item on record; one per run

A rubric item with no judge result is not on record, so it adds no correction.
An arm that lowers corrections by turning the human into an approver is not a
win. An arm that removes procedure-fix corrections and leaves the
technical-or-system-decision corrections with the human is the win.
"""

from __future__ import annotations

from collections import Counter
from typing import TYPE_CHECKING, NamedTuple

from . import wv_score

if TYPE_CHECKING:
    from .wv_types import Doc

PROCEDURE, JUDGMENT = "procedure", "judgment"
TAGS = (PROCEDURE, JUDGMENT)
APPROVAL, UNCLASSIFIED = "approval-only", "unclassified"
PROCEDURE_FIX, DECISION = "procedure-fix", "technical-or-system-decision"
ITEM_TYPES = (PROCEDURE_FIX, DECISION)
CORRECTION_TYPES = (APPROVAL, PROCEDURE_FIX, DECISION, UNCLASSIFIED)
ArmKey = tuple[str, str]
RATINGS = ("tag", "second_rating")
TAG_RULE = (
    "Reading rule: a toolkit win on `procedure` tasks is weak evidence for the release, because "
    "the base model absorbs that value. A win on `judgment` tasks is the release-grade evidence. "
    "The release gate line below comes from the `judgment` split."
)
TAG_AA_NOTE = (
    "The registered A/A control is per track. This table applies the same rule and band to the "
    "pooled runs of each tag. It is for information: a reading outside the band here does not "
    "void the scored runs, and the band was not sized for these larger cells."
)
_CORRECTION_PROXY = (
    "Human correction minutes are `NOT MEASURED`: no human reads an unattended run. The registered "
    "proxy counts the corrections that a human owes after each scored run, by type, from the "
    "frozen mapping in `splits.json`. An accepted run is one `approval-only`. Each failed check "
    "and each rubric item that the judge failed is one `procedure-fix` or one "
    "`technical-or-system-decision`. A run that is void, or that is not accepted with no failed "
    "item on record, is one `unclassified`. A rubric item with no judge result adds no correction "
    "here, so these counts can be lower than the rework items of the track tables, which count "
    "such an item as failed."
)
_CORRECTION_RULE = (
    "Reading rule: an arm that lowers corrections by turning the human into an approver is not a "
    "win. An arm that removes `procedure-fix` corrections and leaves the "
    "`technical-or-system-decision` corrections with the human is the win."
)
CORRECTION_INTRO = (_CORRECTION_PROXY, "", _CORRECTION_RULE)
CORRECTION_HEADER = [
    "Harness",
    "Arm",
    "Runs",
    "approval-only (runs)",
    "procedure-fix (failed items)",
    "technical-or-system-decision (failed items)",
    "unclassified (runs)",
    "Correction minutes",
]


def task_key(track: str, fixture: str) -> str:
    return f"{track}/{fixture}"


def tag_of(splits: Doc, run: Doc, rating: str = "tag") -> str:
    """Return the tag of the task that `run` belongs to.

    `rating` picks the rater: `tag` is the registered tag, `second_rating` is
    the tag of the second rater. A task with no registered tag is an error
    (`KeyError`).

    Returns:
        `procedure` or `judgment`.
    """
    return str(splits["task_tags"][task_key(run["track"], run["fixture"])][rating])


def untagged(runs: list[Doc], splits: Doc) -> list[str]:
    """Name the tasks in `runs` that have no registered tag, such as pilot tasks.

    Returns:
        One line per task with no tag. An empty list means every run has a tag.
    """
    seen = {task_key(run["track"], run["fixture"]) for run in runs}
    return [
        f"{key}: the rows hold this task, and it has no tag"
        for key in sorted(seen - set(splits["task_tags"]))
    ]


def by_tag(runs: list[Doc], splits: Doc, rating: str = "tag") -> list[Doc]:
    """Copy each run with its tag in the `track` field.

    `rating="second_rating"` groups by the tag of the second rater.

    The copy keeps the task name in the `fixture` field, so two tasks that
    share a tag and a fixture stay two slots.

    Returns:
        One copy per run, ready for `wv_score.track_costs`.
    """
    return [
        {
            **run,
            "track": tag_of(splits, run, rating),
            "fixture": task_key(run["track"], run["fixture"]),
        }
        for run in runs
    ]


def tag_costs(
    runs: list[Doc], splits: Doc, rating: str = "tag"
) -> dict[wv_score.Key, wv_score.TrackCost]:
    """Total the scored runs by (harness, arm, tag), under the tags of `rating`.

    Returns:
        The totals, with the tag in the place of the track.
    """
    return wv_score.track_costs(by_tag(runs, splits, rating))


def run_corrections(run: Doc, splits: Doc) -> list[str]:
    """Return the corrections that one scored run needs, by type.

    A failed item with no type in the frozen mapping is an error (`KeyError`).

    Returns:
        One entry per correction. An accepted run gives one `approval-only`.
    """
    if run.get("void"):
        return [UNCLASSIFIED]
    if run.get("accepted"):
        return [APPROVAL]
    mapping = splits["corrections"][run["track"]]
    results = {**(run.get("checks") or {}), **(run.get("judge") or {})}
    return [str(mapping[name]) for name in sorted(results) if not results[name]] or [UNCLASSIFIED]


def correction_counts(runs: list[Doc], splits: Doc) -> dict[ArmKey, Counter[str]]:
    """Count corrections by type for each (harness, arm) over the scored runs.

    Returns:
        A counter per (harness, arm). The key `runs` holds the run count.
    """
    counts: dict[ArmKey, Counter[str]] = {}
    for run in wv_score.scored_runs(runs):
        counter = counts.setdefault((run["harness"], run["arm"]), Counter())
        counter["runs"] += 1
        counter.update(run_corrections(run, splits))
    return counts


def correction_rows(runs: list[Doc], splits: Doc) -> list[list[str]]:
    """Build the body of the correction table, one row per (harness, arm).

    Returns:
        Table cells in the order of `CORRECTION_HEADER`.
    """
    minutes = str(splits["correction_minutes"])
    return [
        [
            harness,
            arm,
            str(count["runs"]),
            *[str(count[kind]) for kind in CORRECTION_TYPES],
            minutes,
        ]
        for (harness, arm), count in sorted(correction_counts(runs, splits).items())
    ]


def tag_intro(splits: Doc) -> list[str]:
    """Write the lines that introduce the tag split: definitions, task counts, agreement.

    Returns:
        Markdown lines.
    """
    lines = [
        "Each scored task carries one tag, registered in `splits.json` before the scored runs:"
    ]
    lines.append("")
    for tag in TAGS:
        tracks = Counter(
            key.split("/")[0] for key, entry in splits["task_tags"].items() if entry["tag"] == tag
        )
        where = ", ".join(f"{track} ({count})" for track, count in sorted(tracks.items()))
        definition = splits["tag_definitions"][tag]
        lines.append(f"- `{tag}`: {definition} Tasks with this tag: {where or 'none'}.")
    agreement = splits["tagging"]["agreement"]
    raters = (
        f"Two raters tagged every task. They gave the same tag to {agreement['same']} tasks out "
        f"of {agreement['tasks']}. Each difference has a written resolution in `splits.json`."
    )
    return [*lines, "", raters, "", TAG_RULE]


class GateExtra(NamedTuple):
    """Evidence that the release gate line lists beside its verdict.

    `tracks` maps a harness to the reading of each `judgment` track. `second`
    maps a harness to its `judgment` reading under the second rater's tags.
    """

    tracks: dict[str, dict[str, wv_score.Reading]]
    second: dict[str, wv_score.Reading]


def _gate_evidence(extra: GateExtra) -> str:
    """Write the sentences that list the `judgment` tracks and the sensitivity reading.

    Returns:
        Two sentences that start with a space.
    """
    harnesses = [
        f"{harness} ({', '.join(f'{t} {r.verdict}' for t, r in sorted(per.items())) or 'none'})"
        for harness, per in sorted(extra.tracks.items())
    ]
    second = [f"{harness} {r.verdict}" for harness, r in sorted(extra.second.items())]
    return (
        f" The `judgment` tracks by harness: {'; '.join(harnesses) or 'none'}."
        f" Under the second rater's tags the `judgment` reading is {'; '.join(second) or 'none'}."
    )


def _not_met(arm: str, procedure: str, loss: str, *, unread: bool) -> str:
    """Write the gate line of a gate that is not met.

    Returns:
        The line, from `Release gate: not met`.
    """
    if unread:
        head = "Release gate: not met. The `judgment` cells gave no reading on any harness."
    elif procedure:
        head = f"Release gate: not met. The only wins of the {arm} arm are `procedure` wins ({procedure})."
    else:
        head = f"Release gate: not met. The {arm} arm wins on neither `judgment` nor `procedure` tasks."
    weak = " That is weak evidence, because the base model absorbs that value."
    return f"{head}{loss}" + (weak if procedure and not unread else "")


def release_gate(
    readings: dict[str, dict[str, wv_score.Reading]],
    arm: str,
    *,
    control_holds: bool,
    complete: bool,
    extra: GateExtra,
) -> str:
    """Write the release gate line from the tag split of `arm` against base.

    `readings` maps a harness to its reading per tag. `control_holds` says if
    the registered A/A control (per track, per harness) holds. `complete`
    says if every expected slot has a scored run. With an incomplete run or a
    control that does not hold, the line reads no reading. The gate is met
    when the arm wins on `judgment` tasks on one harness or more. With no
    reading on `judgment` on every harness it is not met. The line names every
    harness where the arm loses on `judgment` tasks, and lists the evidence of
    `extra`.

    Returns:
        One to four sentences: the gate state and the evidence for it.
    """
    if not complete:
        return "Release gate: no reading: the run is not complete."
    if not control_holds:
        return (
            "Release gate: no reading. The registered A/A control does not hold on every "
            "harness, so the scored runs are invalid."
        )
    found = {
        (tag, verdict): ", ".join(
            sorted(h for h, per in readings.items() if tag in per and per[tag].verdict == verdict)
        )
        for tag in TAGS
        for verdict in (wv_score.WINS, wv_score.LOSES)
    }
    lost = found[JUDGMENT, wv_score.LOSES]
    loss = f" It loses on `judgment` tasks on {lost}." if lost else ""
    evidence = _gate_evidence(extra)
    if found[JUDGMENT, wv_score.WINS]:
        where = found[JUDGMENT, wv_score.WINS]
        return (
            f"Release gate: met. The {arm} arm wins on `judgment` tasks on {where}.{loss} "
            f"A `judgment` win is the release-grade evidence.{evidence}"
        )
    cells = [per[JUDGMENT] for per in readings.values() if JUDGMENT in per]
    unread = bool(cells) and all(r.verdict == wv_score.NO_READING for r in cells)
    line = _not_met(arm, found[PROCEDURE, wv_score.WINS], loss, unread=unread)
    return line + evidence


def _tag_problems(splits: Doc, tasks: Doc) -> list[str]:
    tags = splits.get("task_tags") or {}
    wanted = {task_key(t, f) for t in tasks["tracks"] for f in tasks["scored_fixtures"]}
    problems = [f"task tags differ from the scored tasks: {sorted(wanted ^ set(tags))}"] * (
        wanted != set(tags)
    )
    for key in sorted(tags):
        entry = tags[key]
        if entry.get("tag") not in TAGS:
            problems.append(f"{key}: tag must be one of {TAGS}")
        if entry.get("tag") not in {entry.get("first_rating"), entry.get("second_rating")}:
            problems.append(f"{key}: tag must equal first_rating or second_rating")
        if not str(entry.get("reason") or "").strip():
            problems.append(f"{key}: the tag has no reason")
        differs = entry.get("first_rating") != entry.get("second_rating")
        if differs and not str(entry.get("resolution") or "").strip():
            problems.append(f"{key}: the two ratings differ and no resolution is on record")
    return problems


def _tagging_problems(splits: Doc) -> list[str]:
    tags = splits.get("task_tags") or {}
    tagging = splits.get("tagging") or {}
    same = sum(
        1 for entry in tags.values() if entry.get("first_rating") == entry.get("second_rating")
    )
    claimed = tagging.get("agreement")
    problems = []
    if claimed != {"same": same, "tasks": len(tags)}:
        problems.append(
            f"tagging.agreement is {claimed}, the ratings give {same} same of {len(tags)} tasks"
        )
    limits = tagging.get("limits")
    if not (limits and isinstance(limits, list)):
        problems.append("tagging.limits must be a non-empty list")
    return problems


def _mapping_problems(splits: Doc, tasks: Doc) -> list[str]:
    problems: list[str] = []
    corrections = splits.get("corrections") or {}
    for track, spec in sorted(tasks["tracks"].items()):
        mapping = corrections.get(track) or {}
        items = set(spec["checks"]) | {item["id"] for item in spec["rubric"]}
        if items != set(mapping):
            problems.append(
                f"{track}: mapping differs from the items: {sorted(items ^ set(mapping))}"
            )
        problems += [
            f"{track}/{name}: type must be one of {ITEM_TYPES}"
            for name in sorted(mapping)
            if mapping[name] not in ITEM_TYPES
        ]
    return problems


def validate(splits: Doc, tasks: Doc) -> list[str]:
    """Check the registered tags and the correction mapping against the task set.

    Returns:
        One line per problem. An empty list means the registration is whole.
    """
    return (
        _tag_problems(splits, tasks) + _tagging_problems(splits) + _mapping_problems(splits, tasks)
    )
