#!/usr/bin/env python3
"""Run a frozen friction-issue snapshot through the factory loop queue of this checkout.

The runner imports ``scripts.factory.loop_queue`` from the checkout it lives in, so the
same file measures an old commit and a new one. It prints the count per status and, for
every issue, the status, the gate path, the missing fields, and the failed and total
runs. ``comment_derived_states`` counts the statuses that came from a comment: an
``attempted`` issue that does not carry the label of ``state_labels.attempted``.

Exit codes:
    0 - ok
    2 - the snapshot or the blueprint is unreadable
"""

from __future__ import annotations

import argparse
import importlib
import inspect
import json
import sys
from pathlib import Path
from typing import TYPE_CHECKING, cast

if TYPE_CHECKING:
    from collections.abc import Sequence

    from scripts.factory.loop_core import Issue, JsonObject

ROOT = Path(__file__).resolve().parents[2]
FALLBACK_ATTEMPTED_LABEL = "friction:attempted"
EXIT_OK = 0
EXIT_CONFIG = 2
ROW_KEYS = ("status", "gate_path", "failed_runs", "total_runs", "missing_fields", "problems")


def _labels(issue: Issue) -> set[str]:
    entries = cast("list[JsonObject]", issue.get("labels") or [])
    names = [entry.get("name") for entry in entries]
    return {name for name in names if isinstance(name, str)}


def _load_config() -> JsonObject:
    """Read ``config`` from the blueprint of this checkout.

    Returns:
        The blueprint config, the one the queue reads.
    """
    sys.path.insert(0, str(ROOT))
    config_module = importlib.import_module("scripts.factory.loop_config")
    core = importlib.import_module("scripts.factory.loop_core")
    return cast("JsonObject", config_module.load_blueprint(core.DEFAULT_BLUEPRINT)["config"])


def _attempted_label(config: JsonObject) -> str:
    """Name the attempted label from ``state_labels.attempted``.

    Returns:
        The configured label. A checkout older than the label map falls back to the
        default name.
    """
    labels = cast("JsonObject", config.get("state_labels") or {})
    return cast("str", labels.get("attempted", FALLBACK_ATTEMPTED_LABEL))


def _run_queue(snapshot: JsonObject, config: JsonObject) -> JsonObject:
    """Call ``build_queue`` of this checkout, with or without the comments argument.

    Returns:
        The queue.
    """
    queue_module = importlib.import_module("scripts.factory.loop_queue")
    issues = snapshot["issues"]
    parameters = inspect.signature(queue_module.build_queue).parameters
    if "comments_by_issue" in parameters:
        raw = cast("JsonObject", snapshot["comments_by_issue"])
        comments = {int(key): value for key, value in raw.items()}
        return cast("JsonObject", queue_module.build_queue(issues, comments, config))
    return cast("JsonObject", queue_module.build_queue(issues, config))


def _rows(queue: JsonObject) -> dict[int, JsonObject]:
    """Index the queue items by issue number, with the fields the eval reports.

    Returns:
        One row per issue. A status that this checkout lacks is skipped.
    """
    return {
        cast("int", item["issue"]): {
            "status": status,
            **{key: item.get(key) for key in ROW_KEYS[1:]},
        }
        for status, items in queue.items()
        if isinstance(items, list)
        for item in cast("list[JsonObject]", items)
    }


def summarize(snapshot: JsonObject, config: JsonObject | None = None) -> JsonObject:
    """Run the snapshot and describe the result.

    Args:
        snapshot: The frozen snapshot.
        config: The blueprint config. The default reads this checkout's blueprint.

    Returns:
        ``counts``, ``issues`` (one row per issue, by number), and ``comment_derived_states``.
    """
    config = config or _load_config()
    attempted_label = _attempted_label(config)
    queue = _run_queue(snapshot, config)
    issues = cast("list[Issue]", snapshot["issues"])
    labels = {issue.get("number"): _labels(issue) for issue in issues}
    rows = _rows(queue)
    derived = [
        number
        for number, row in rows.items()
        if row["status"] == "attempted" and attempted_label not in labels.get(number, set())
    ]
    return {
        "captured_at": snapshot.get("captured_at"),
        "counts": queue["counts"],
        "issues": {str(number): rows[number] for number in sorted(rows)},
        "comment_derived_states": len(derived),
    }


def render_human(result: JsonObject) -> str:
    """Format the result as text.

    Returns:
        One count line and one line per issue.
    """
    lines = [f"counts: {json.dumps(result['counts'], sort_keys=True)}"]
    issues = cast("dict[str, JsonObject]", result["issues"])
    for number, row in issues.items():
        parts = [f"{key}={row[key]}" for key in ("gate_path", "failed_runs", "total_runs")]
        lines.append(f"{number} {row['status']} {' '.join(parts)} missing={row['missing_fields']}")
    lines.append(f"comment_derived_states: {result['comment_derived_states']}")
    return "\n".join(lines)


def _parse_args(argv: Sequence[str] | None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--snapshot", required=True, type=Path, help="Path to the snapshot JSON.")
    parser.add_argument("--format", choices=("json", "human"), default="human")
    return parser.parse_args(argv)


def main(argv: Sequence[str] | None = None) -> int:
    """Run the eval.

    Returns:
        0 on success, 2 when the snapshot is unreadable.
    """
    args = _parse_args(argv)
    try:
        snapshot = cast("JsonObject", json.loads(args.snapshot.read_text(encoding="utf-8")))
        result = summarize(snapshot)
    except (OSError, ValueError, KeyError) as error:
        print(f"error: cannot read the snapshot: {error}", file=sys.stderr)
        return EXIT_CONFIG
    print(
        json.dumps(result, indent=2, sort_keys=True)
        if args.format == "json"
        else render_human(result)
    )
    return EXIT_OK


if __name__ == "__main__":
    sys.exit(main())
