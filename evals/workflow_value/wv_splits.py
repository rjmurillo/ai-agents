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
from typing import TYPE_CHECKING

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
    "here. So these counts can be lower than the rework items of the track tables, which count "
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
    runs: list[Doc], splits: Doc, rating: str = "tag", acceptance: str = wv_score.GATED
) -> dict[wv_score.Key, wv_score.TrackCost]:
    """Total the scored runs by (harness, arm, tag), under the tags of `rating`.

    The accepted counts follow `acceptance`, the gated reading unless the caller
    asks for the advisory judged one (ADR-132 rule 2.2 and 2.3).

    Returns:
        The totals, with the tag in the place of the track.
    """
    return wv_score.track_costs(by_tag(runs, splits, rating), acceptance)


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
