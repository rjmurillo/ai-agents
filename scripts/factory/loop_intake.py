"""The ``intake-sync`` and ``mark-attempted`` subcommands: label state on friction issues.

Per-issue state lives in GitHub labels, so another agent can act on it. The loop owns three
labels, ``needs_format``, ``below_threshold``, and ``outside_cause`` (``config.state_labels``),
and keeps them equal to the queue status. The friction judge sets ``unmeasured``, and the
loop sets ``attempted`` only through ``mark-attempted``. A bot that triages issues can set these two
as well, with no knowledge of the loop. The queue ignores such a label, and
``intake-sync`` removes it.
"""

from __future__ import annotations

from typing import TYPE_CHECKING, cast
from urllib.parse import quote

from scripts.factory import loop_github as github
from scripts.factory.loop_config import load_blueprint
from scripts.factory.loop_core import EXIT_OK, Json, JsonObject
from scripts.factory.loop_gate import label_names
from scripts.factory.loop_queue import STATUSES, fetch_queue

if TYPE_CHECKING:
    import argparse
    from collections.abc import Mapping

    from scripts.factory.loop_config import Config, OutsideCause
    from scripts.factory.loop_core import Issue
    from scripts.github_core.api import RepoInfo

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


def outside_cause_comment(item: JsonObject, label: str) -> str:
    """Write the history comment with the cause, its proof, and the link to the whole list.

    Returns:
        The comment text.
    """
    entry = cast("OutsideCause", item["outside_cause"])
    proof = ", ".join(f"#{number}" for number in entry["proof"])
    issues = cast("str", item["url"]).rpartition("/")[0]
    return (
        "The factory loop does not work on this issue: its cause is outside this repository.\n\n"
        f"- Cause: {entry['cause']}\n"
        f"- Proof: {proof}\n"
        f"- Matched: key `{entry['key']}` and error `{entry['error']}`, from `outside_causes` in "
        "the loop's `blueprint.yaml`\n\n"
        f"All open issues with such a cause: {issues}?q=is%3Aissue+is%3Aopen+"
        f"label%3A%22{quote(label)}%22\n\n"
        f"The loop clears the `{label}` label on its next intake when the entry no longer matches."
    )


def intake_labels(config: Config) -> tuple[tuple[str, str], ...]:
    """Pair each status the loop labels with its label name.

    Returns:
        ``(status, label)`` for needs_format, below_threshold, and outside_cause.
    """
    labels = config["state_labels"]
    return (
        ("needs_format", labels["needs_format"]),
        ("below_threshold", labels["below_threshold"]),
        ("outside_cause", labels["outside_cause"]),
    )


def _comment_for(state: str, item: JsonObject, config: Config) -> str:
    match state:
        case "needs_format":
            return needs_format_comment(item, config["state_labels"]["needs_format"])
        case "outside_cause":
            return outside_cause_comment(item, config["state_labels"]["outside_cause"])
        case _:
            return below_threshold_comment(item, config)


def _removal(number: int, label: str) -> JsonObject:
    return {"issue": number, "action": "remove", "label": label, "comment": None}


def _bot_label_removals(bot_labels: Mapping[int, set[str]]) -> list[JsonObject]:
    return [
        _removal(number, label) for number, labels in bot_labels.items() for label in sorted(labels)
    ]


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


def _has_bot_label(repo: RepoInfo, number: int, label: str) -> bool:
    # The events come last: they show a person who set the label again a moment ago.
    if label not in label_names(github.fetch_issue(repo.owner, repo.repo, number)):
        return False
    return label in github.bot_set_labels(repo.owner, repo.repo, number)


def cmd_intake_sync(args: argparse.Namespace) -> tuple[int, JsonObject]:
    config = load_blueprint(args.blueprint)["config"]
    read = fetch_queue(config)
    removals = _bot_label_removals(read.bot_labels)
    done: list[Json] = []
    for action in removals + plan_sync(read.issues, read.queue, config):
        applied = not args.dry_run
        if applied and action in removals:
            # A person can set the label again after the queue read.
            applied = _has_bot_label(read.repo, cast("int", action["issue"]), str(action["label"]))
        if applied:
            _apply(read.repo.owner, read.repo.repo, action)
        done.append({**action, "applied": applied})
    return EXIT_OK, {"dry_run": args.dry_run, "actions": done}


def cmd_mark_attempted(args: argparse.Namespace) -> tuple[int, JsonObject]:
    config = load_blueprint(args.blueprint)["config"]
    repo = github.current_repo()
    label = config["state_labels"]["attempted"]
    applied = not args.dry_run
    names: list[str] = ["add"]
    # GitHub records no event for a label that is already there. A bot's label must go
    # first, or the queue would keep ignoring it.
    if _has_bot_label(repo, args.issue, label):
        names.insert(0, "remove")
        if applied:
            github.remove_label(repo.owner, repo.repo, args.issue, label)
    if applied:
        github.add_labels(repo.owner, repo.repo, args.issue, [label])
    actions: list[Json] = [
        {"issue": args.issue, "action": name, "label": label, "applied": applied} for name in names
    ]
    return EXIT_OK, {"dry_run": args.dry_run, "actions": actions}
