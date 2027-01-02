"""The review threads of a judge case, and the GraphQL query for one object by its ID."""

from __future__ import annotations

import re
from typing import TYPE_CHECKING

from scripts.factory.loop_proof.fake_github import views
from scripts.factory.loop_proof.fake_github.store import NOT_SERVED, Item, ServiceError

if TYPE_CHECKING:
    from collections.abc import Iterator

    from scripts.factory.loop_proof.fake_github.graphql import GraphQL

#: The IDs of the objects that ``find_node`` can find.
FOUND = re.compile(r"(?:I|IC|PR|PRR|PRRC|PRRT)_")


def thread_node(row: Item, moment: str) -> Item:
    """
    Returns:
        One review thread as GraphQL shows it.
    """
    comment = {
        "id": "PRRC_1",
        "databaseId": 8001,
        "body": row["body"],
        "author": {"login": "reviewer-bot"},
        "authorAssociation": "NONE",
        "path": row["path"],
        "line": 40,
        "originalLine": 40,
        "startLine": None,
        "url": f"{views.WEB}/pull/1#discussion_r8001",
        "createdAt": moment,
        "publishedAt": moment,
        "updatedAt": moment,
        "isMinimized": False,
        "minimizedReason": None,
        "outdated": False,
        "replyTo": None,
    }
    place = {"line": 40, "startLine": None, "originalLine": 40, "originalStartLine": None}
    side = {"diffSide": "RIGHT", "startDiffSide": None, "subjectType": "LINE"}
    state = {"isOutdated": False, "isCollapsed": False, "resolvedBy": None}
    return {**row, **place, **side, **state, "comments": views.Connection([comment])}


def reviews(item: Item) -> list[Item]:
    """
    Returns:
        The review behind each thread. It gives no verdict.
    """
    moment = item["created_at"]
    return [
        {
            "id": "PRR_1",
            "databaseId": 8000,
            "author": {"login": "reviewer-bot"},
            "authorAssociation": "NONE",
            "body": "",
            "state": "COMMENTED",
            "submittedAt": moment,
        }
        for _ in item["pr"]["threads"]
    ]


def _parts(node: Item) -> Iterator[Item]:
    """
    Yields:
        An issue or a pull request, and each object below it that has an ID, with its type.
    """
    yield node
    for row in node["comments"]:
        yield {**row, "__typename": "IssueComment"}
    up = {"pullRequest": node}
    for row in node.get("reviews", ()):
        yield {**row, **up, "__typename": "PullRequestReview"}
    for thread in node.get("reviewThreads", ()):
        yield {**thread, **up, "__typename": "PullRequestReviewThread"}
        for row in thread["comments"]:
            yield {**row, **up, "__typename": "PullRequestReviewComment"}


def find_node(graphql: GraphQL, args: Item) -> Item:
    """
    Returns:
        The object that the ``node`` query asks for.

    Raises:
        ServiceError: No object has this ID, or this fake cannot find objects of its type.
    """
    name = str(args.get("id"))
    if not FOUND.match(name):
        raise ServiceError(501, f"the node {name!r} {NOT_SERVED}")
    for item in graphql.store.items():
        for part in _parts(graphql.node(item)):
            if part["id"] == name:
                return part
    # The real GitHub gave this message on 2027-01-02.
    raise ServiceError(200, f"Could not resolve to a node with the global id of '{name}'")
