"""The ``intake-sync`` and ``mark-attempted`` subcommands: label state on friction issues.

Per-issue state lives in GitHub labels, so another agent can act on it. Only users with
triage or write access can set a label, so a label is trusted state. The loop owns two
labels, ``needs_format`` and ``below_threshold`` (``config.state_labels``), and keeps them
equal to the queue status. It never touches the ``unmeasured`` label (the friction judge
sets it) and sets ``attempted`` only through ``mark-attempted``.
"""

from __future__ import annotations

from typing import TYPE_CHECKING, cast

from scripts.factory import loop_github as github
from scripts.factory.loop_config import load_blueprint
from scripts.factory.loop_core import EXIT_OK, Json, JsonObject
from scripts.factory.loop_gate import label_names
from scripts.factory.loop_queue import STATUSES, fetch_queue

if TYPE_CHECKING:
    import argparse

    from scripts.factory.loop_config import Config
    from scripts.factory.loop_core import Issue

PERCENT = 100


def status_by_issue(queue: JsonObject) -> dict[int, JsonObject]:
    """Index the queue items by issue number.

    Returns:
        One item per issue, with its ``status``.
    """
    return {
        cast("int", item["issue"]): item
        for status in STATUSES
        for item in cast("list[JsonObject]", queue[status])
    }


def needs_format_comment(item: JsonObject, label: str) -> str:
    """Write the history comment that names the fields a body lacks.

    Returns:
        The comment text.
    """
    fields = "\n".join(f"- {field}" for field in cast("list[str]", item["missing_fields"]))
    return (
        "The factory loop cannot act on this issue yet. The body lacks:\n\n"
        f"{fields}\n\n"
        f"Add them and the loop clears the `{label}` label on its next intake."
    )


def below_threshold_comment(item: JsonObject, config: Config) -> str:
    """Write the history comment with the count, the rate if known, and the gate.

    Returns:
        The comment text.
    """
    rate, total = item["failure_rate"], item["total_runs"]
    rate_text = (
        f"{item['failed_runs']} of {total} runs failed ({cast('float', rate) * PERCENT:.0f}%)"
        if rate is not None
        else "no run total in the body, so no failure rate"
    )
    return (
        f"Failed runs: {item['failed_runs']}. Failure rate: {rate_text}.\n\n"
        f"The loop acts at {config['min_failed_runs']} failed runs, or at "
        f"{config['min_rate_runs']} runs or more with a failure rate of "
        f"{config['min_failure_rate'] * PERCENT:.0f}% or more."
    )


def intake_labels(config: Config) -> tuple[tuple[str, str], ...]:
    """Pair each status the loop labels with its label name.

    Returns:
        ``(status, label)`` for needs_format and below_threshold.
    """
    labels = config["state_labels"]
    return (
        ("needs_format", labels["needs_format"]),
        ("below_threshold", labels["below_threshold"]),
    )


def _comment_for(state: str, item: JsonObject, config: Config) -> str:
    if state == "needs_format":
        return needs_format_comment(item, config["state_labels"]["needs_format"])
    return below_threshold_comment(item, config)


def plan_sync(issues: list[Issue], queue: JsonObject, config: Config) -> list[JsonObject]:
    """Compare each trusted issue's intake labels with its status.

    Returns:
        One action per label to add (with its comment) or remove, in issue order.
    """
    items = status_by_issue(queue)
    actions: list[JsonObject] = []
    for issue in issues:
        item = items.get(issue.get("number", -1))
        if item is None or item["status"] == "untrusted":
            continue
        labels = label_names(issue)
        for state, label in intake_labels(config):
            wanted = item["status"] == state
            if wanted == (label in labels):
                continue
            comment = _comment_for(state, item, config) if wanted else None
            actions.append(
                {
                    "issue": item["issue"],
                    "action": "add" if wanted else "remove",
                    "label": label,
                    "comment": comment,
                }
            )
    return actions


def _apply(owner: str, repo: str, action: JsonObject) -> None:
    number, label = cast("int", action["issue"]), cast("str", action["label"])
    if action["action"] == "remove":
        github.remove_label(owner, repo, number, label)
        return
    github.post_comment(owner, repo, number, cast("str", action["comment"]))
    github.add_labels(owner, repo, number, [label])


def cmd_intake_sync(args: argparse.Namespace) -> tuple[int, JsonObject]:
    config = load_blueprint(args.blueprint)["config"]
    read = fetch_queue(config)
    actions = plan_sync(read.issues, read.queue, config)
    if not args.dry_run:
        for action in actions:
            _apply(read.repo.owner, read.repo.repo, action)
    applied = not args.dry_run
    return EXIT_OK, {
        "dry_run": args.dry_run,
        "actions": [{**a, "applied": applied} for a in actions],
    }


def cmd_mark_attempted(args: argparse.Namespace) -> tuple[int, JsonObject]:
    config = load_blueprint(args.blueprint)["config"]
    repo = github.current_repo()
    label = config["state_labels"]["attempted"]
    if not args.dry_run:
        github.add_labels(repo.owner, repo.repo, args.issue, [label])
    action: Json = {
        "issue": args.issue,
        "action": "add",
        "label": label,
        "applied": not args.dry_run,
    }
    return EXIT_OK, {"dry_run": args.dry_run, "actions": [action]}
