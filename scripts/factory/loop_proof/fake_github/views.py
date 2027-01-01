"""The shapes of one item: the REST object, and the node that GraphQL and ``--json`` read."""

from __future__ import annotations

from collections import UserList

from scripts.factory.loop_proof.fake_github.store import MAIN, SLUG, Item, Store

API = f"https://api.github.com/repos/{SLUG}"
WEB = f"https://github.com/{SLUG}"
CHECK_NAME = "Required checks"
#: How ``git diff --raw`` marks a file, and how the REST API names it.
STATUS = {"A": "added", "D": "removed"}


class Connection(UserList[Item]):
    """A GraphQL connection. ``gh --json`` shows it as a plain list."""


def url(item: Item) -> str:
    return f"{WEB}/{'pull' if item['pr'] else 'issues'}/{item['number']}"


def rest_user(login: str) -> Item:
    return {"login": login, "id": 1, "type": "User", "html_url": f"https://github.com/{login}"}


def rest_label(store: Store, name: str) -> Item:
    return {"name": name, **store.data["labels"].get(name, {"color": "ededed"})}


def rest_comment(row: Item) -> Item:
    return {
        "id": row["id"],
        "body": row["body"],
        "user": rest_user(row["login"]),
        "author_association": "OWNER",
        "created_at": row["created_at"],
        "updated_at": row["updated_at"],
        "html_url": f"{WEB}/issues/{row['number']}#issuecomment-{row['id']}",
        "url": f"{API}/issues/comments/{row['id']}",
    }


def rest_event(store: Store, row: Item) -> Item:
    shown = {k: v for k, v in row.items() if k not in {"login", "label"}}
    shown["actor"] = rest_user(row["login"])
    if "label" in row:
        shown["label"] = rest_label(store, row["label"])
    return shown


def rest_issue(store: Store, item: Item) -> Item:
    waiting = [n for n in item["blocked_by"] if store.item(n)["state"] == "open"]
    names = ("number", "title", "body", "state", "state_reason", "closed_at")
    dates = ("created_at", "updated_at")
    shown: Item = {
        **{name: item[name] for name in (*names, *dates)},
        "id": item["number"] * 10,
        "node_id": f"I_{item['number']}",
        "user": rest_user(item["login"]),
        "author_association": "OWNER",
        "labels": [rest_label(store, name) for name in item["labels"]],
        "milestone": {"title": item["milestone"]} if item["milestone"] else None,
        "assignees": [rest_user(name) for name in item["assignees"]],
        "comments": len(item["comments"]),
        "html_url": url(item),
        "url": f"{API}/issues/{item['number']}",
        "issue_dependencies_summary": {
            "blocked_by": len(waiting),
            "total_blocked_by": len(item["blocked_by"]),
            "blocking": 0,
            "total_blocking": 0,
        },
        "sub_issues_summary": {"total": 0, "completed": 0, "percent_completed": 0},
    }
    if item["pr"]:
        shown["pull_request"] = {"merged_at": item["pr"]["merged_at"], "html_url": url(item)}
    return shown


def rest_pull(store: Store, item: Item) -> Item:
    pull = item["pr"]
    clean = bool(item["state"] == "open" and store.merged_tree(item))
    side = {"repo": {"full_name": SLUG}, "user": rest_user(store.login)}
    return {
        **rest_issue(store, item),
        "node_id": f"PR_{item['number']}",
        "url": f"{API}/pulls/{item['number']}",
        "draft": pull["draft"],
        "merged": bool(pull["merged_at"]),
        "merged_at": pull["merged_at"],
        "merge_commit_sha": pull["merge_sha"],
        "mergeable": clean,
        "mergeable_state": "clean" if clean else "dirty",
        "merged_by": rest_user(store.login) if pull["merged_at"] else None,
        "auto_merge": None,
        "requested_reviewers": [],
        "head": {**side, "ref": pull["head"], "sha": store.head_sha(item)},
        "base": {**side, "ref": pull["base"], "sha": pull["base_sha"]},
    }


def files(store: Store, item: Item) -> list[Item]:
    merge_base = store.git("merge-base", item["pr"]["base_sha"], store.head_sha(item))
    rows = store.git(
        "diff", "--raw", "--numstat", "--no-renames", merge_base, store.head_sha(item)
    ).splitlines()
    marks = [row.partition("\t") for row in rows if row.startswith(":")]
    status = {path: STATUS.get(mark[-1], "modified") for mark, _, path in marks}
    parts = [row.split("\t") for row in rows if not row.startswith(":")]
    return [
        {
            "path": path,
            "filename": path,
            "additions": 0 if plus == "-" else int(plus),
            "deletions": 0 if minus == "-" else int(minus),
            "changeType": {"removed": "DELETED"}.get(status[path], status[path].upper()),
            "status": status[path],
        }
        for plus, minus, path in parts
    ]


def size(store: Store, item: Item) -> Item:
    changed = files(store, item)
    return {
        "changed_files": len(changed),
        "commits": len(commits(store, item)),
        "additions": sum(row["additions"] for row in changed),
        "deletions": sum(row["deletions"] for row in changed),
    }


def comparison(store: Store, base: str, head: str) -> Item:
    counts = store.git("rev-list", "--left-right", "--count", f"{base}...{head}").split()
    behind, ahead = (int(count) for count in counts)
    names = {(False, False): "identical", (False, True): "ahead", (True, False): "behind"}
    status = names.get((bool(behind), bool(ahead)), "diverged")
    return {"status": status, "ahead_by": ahead, "behind_by": behind, "total_commits": ahead}


def commits(store: Store, item: Item) -> list[Item]:
    span = f"{item['pr']['base_sha']}..{store.head_sha(item)}"
    rows = store.git("log", "--reverse", "--format=%H%x1f%cI%x1f%an%x1f%B%x1e", span).split("\x1e")
    shown = []
    for row in rows:
        if row.strip():
            sha, date, author, message = row.strip().split("\x1f", 3)
            shown.append({"oid": sha, "committedDate": date, "author": author, "message": message})
    return shown


def check_run() -> Item:
    # No workflow runs here. The proof report names this gap: the check is canned.
    run = {
        "databaseId": 1,
        "runAttempt": 1,
        "event": "pull_request",
        "workflow": {"name": CHECK_NAME, "resourcePath": f"/{SLUG}/actions/workflows/required.yml"},
    }
    return {
        "__typename": "CheckRun",
        "name": CHECK_NAME,
        "workflowName": CHECK_NAME,
        "status": "COMPLETED",
        "conclusion": "SUCCESS",
        "detailsUrl": f"{WEB}/actions/runs/1",
        "startedAt": None,
        "completedAt": None,
        "isRequired": True,
        "checkSuite": {"workflowRun": run},
    }


def _commit_node(row: Item) -> Item:
    headline, _, rest = row["message"].partition("\n")
    rollup = {"state": "SUCCESS", "contexts": Connection([check_run()])}
    return {
        "oid": row["oid"],
        "committedDate": row["committedDate"],
        "message": row["message"],
        "messageHeadline": headline,
        "messageBody": rest.strip(),
        "authors": Connection([{"name": row["author"]}]),
        "checkSuites": Connection([{"createdAt": row["committedDate"]}]),
        "statusCheckRollup": rollup,
    }


def commit_node(store: Store, ref: str) -> Item | None:
    sha = store.sha(ref)
    if not sha:
        return None
    date, author, message = store.git("log", "-1", "--format=%cI%x1f%an%x1f%B", sha).split(
        "\x1f", 2
    )
    row = {"oid": sha, "committedDate": date, "author": author, "message": message.strip()}
    return {"__typename": "Commit", **_commit_node(row)}


def _user(login: str) -> Item:
    return {"__typename": "User", "login": login, "is_bot": False, "name": login, "id": "U_1"}


def reference(item: Item) -> Item:
    names = ("number", "title")
    return {
        "id": f"I_{item['number']}",
        **{name: item[name] for name in names},
        "state": item["state"].upper(),
        "url": url(item),
        "repository": {"nameWithOwner": SLUG},
    }


def issue_node(store: Store, item: Item) -> Item:
    comments = [
        {
            "id": f"IC_{row['id']}",
            "databaseId": row["id"],
            "body": row["body"],
            "author": _user(row["login"]),
            "authorAssociation": "OWNER",
            "createdAt": row["created_at"],
            "updatedAt": row["updated_at"],
            "url": f"{url(item)}#issuecomment-{row['id']}",
            "isMinimized": False,
        }
        for row in item["comments"]
    ]
    blocking = [other for other in store.items() if item["number"] in other["blocked_by"]]
    return {
        **reference(item),
        "__typename": "Issue",
        "body": item["body"],
        "closed": item["state"] == "closed",
        "stateReason": (item["state_reason"] or "").upper() or None,
        "author": _user(item["login"]),
        "authorAssociation": "OWNER",
        "labels": Connection({"id": n, **rest_label(store, n)} for n in item["labels"]),
        "assignees": Connection(_user(name) for name in item["assignees"]),
        "milestone": {"title": item["milestone"], "number": 1} if item["milestone"] else None,
        "comments": Connection(comments),
        "createdAt": item["created_at"],
        "updatedAt": item["updated_at"],
        "closedAt": item["closed_at"],
        "blockedBy": Connection(reference(store.item(n)) for n in item["blocked_by"]),
        "blocking": Connection(reference(other) for other in blocking),
        "subIssues": Connection(),
        "relatesTo": Connection(),
        "parent": None,
        "closedByPullRequestsReferences": Connection(),
        "projectItems": Connection(),
        "timelineItems": Connection(),
    }


def _merge_state(store: Store, item: Item) -> tuple[str, str]:
    if item["state"] != "open":
        return "UNKNOWN", "UNKNOWN"
    if not store.merged_tree(item):
        return "CONFLICTING", "DIRTY"
    return "MERGEABLE", "DRAFT" if item["pr"]["draft"] else "CLEAN"


def pull_node(store: Store, item: Item) -> Item:
    pull = item["pr"]
    merged = pull["merged_at"]
    changed = files(store, item)
    mergeable, merge_state = _merge_state(store, item)
    rows = [{"commit": _commit_node(row)} for row in commits(store, item)]
    return {
        **issue_node(store, item),
        "id": f"PR_{item['number']}",
        "__typename": "PullRequest",
        "state": "MERGED" if merged else item["state"].upper(),
        "merged": bool(merged),
        "mergedAt": merged,
        "mergedBy": _user(store.login) if merged else None,
        "mergeCommit": commit_node(store, pull["merge_sha"]) if merged else None,
        "mergeable": mergeable,
        "mergeStateStatus": merge_state,
        "isDraft": pull["draft"],
        "isCrossRepository": False,
        "headRefName": pull["head"],
        "headRefOid": store.head_sha(item),
        "headRepository": {"name": "ai-agents", "nameWithOwner": SLUG},
        "headRepositoryOwner": _user(store.login),
        "baseRefName": pull["base"],
        "baseRefOid": store.sha(MAIN),
        "baseRepository": {"defaultBranchRef": {"name": "main"}, "nameWithOwner": SLUG},
        "autoMergeRequest": None,
        "isInMergeQueue": False,
        "reviewDecision": "",
        "reviews": Connection(),
        "latestReviews": Connection(),
        "latestOpinionatedReviews": Connection(),
        "reviewRequests": Connection(),
        "reviewThreads": Connection(),
        "closingIssuesReferences": Connection(),
        "files": Connection(changed),
        "changedFiles": len(changed),
        "additions": sum(row["additions"] for row in changed),
        "deletions": sum(row["deletions"] for row in changed),
        "commits": Connection(rows),
        "statusCheckRollup": {"state": "SUCCESS", "contexts": Connection([check_run()])},
    }
