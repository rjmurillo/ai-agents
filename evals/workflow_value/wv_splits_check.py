"""Check `splits.json` against `tasks.json`: the tags, the agreement, and the mapping."""

from __future__ import annotations

from typing import TYPE_CHECKING

from .wv_splits import ITEM_TYPES, TAGS, task_key

if TYPE_CHECKING:
    from .wv_types import Doc

RATER_FIELDS = ("first_rating", "second_rating")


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
        problems += [
            f"{key}: {rating} must be one of {TAGS}"
            for rating in RATER_FIELDS
            if entry.get(rating) not in TAGS
        ]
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
