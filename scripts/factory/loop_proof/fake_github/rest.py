"""The REST endpoints that the loop, the judge, and the GitHub skill call."""

from __future__ import annotations

import re
from collections.abc import Callable
from urllib.parse import parse_qs, unquote, urlsplit

from scripts.factory.loop_proof.fake_github import views
from scripts.factory.loop_proof.fake_github.store import (
    MAIN,
    SLUG,
    Item,
    ServiceError,
    Store,
    Value,
)

Query = dict[str, str]
Handler = Callable[..., Value]
Test = Callable[[Item, str], bool]
_WORD = re.compile(r'(-?[\w-]+):("[^"]*"|\S+)|("[^"]*"|\S+)')


def _names(value: Value) -> list[str]:
    rows = value if isinstance(value, list) else [value]
    return [row["name"] if isinstance(row, dict) else str(row) for row in rows if row]


def _nothing(_: Query, *__: str) -> list[Value]:
    return []


def _no_runs(_: Query) -> Item:
    return {"total_count": 0, "workflow_runs": []}


def _rate_limit(_: Query) -> Item:
    bucket = {"limit": 5000, "remaining": 4999, "reset": 4102444800}
    return {"resources": {"core": bucket, "graphql": bucket, "search": bucket}}


class Rest:
    """Routes one request to its handler."""

    def __init__(self, store: Store) -> None:
        self.store = store
        number = r"(\d+)"
        home = f"repos/{SLUG}"
        self.routes: list[tuple[str, str, Handler]] = [
            ("GET", "user", self._user),
            ("GET", "rate_limit", _rate_limit),
            ("GET", "search/issues", self._search_issues),
            ("GET", f"{home}", self._repository),
            ("GET", f"{home}/issues", self._list_issues),
            ("POST", f"{home}/issues", self._create_issue),
            ("GET", f"{home}/issues/{number}", self._issue),
            ("PATCH", f"{home}/issues/{number}", self._edit_issue),
            ("GET", f"{home}/issues/{number}/comments", self._comments),
            ("POST", f"{home}/issues/{number}/comments", self._add_comment),
            ("GET", f"{home}/issues/comments/{number}", self._comment),
            ("PATCH", f"{home}/issues/comments/{number}", self._edit_comment),
            ("GET", f"{home}/issues/{number}/labels", self._labels_of),
            ("POST", f"{home}/issues/{number}/labels", self._add_labels),
            ("DELETE", f"{home}/issues/{number}/labels/(.+)", self._remove_label),
            ("GET", f"{home}/issues/{number}/(?:events|timeline)", self._events),
            ("GET", f"{home}/issues/{number}/dependencies/blocked_by", self._blocked_by),
            ("POST", f"{home}/issues/{number}/dependencies/blocked_by", self._block),
            ("GET", f"{home}/issues/{number}/(?:sub_issues|dependencies/blocking)", _nothing),
            ("GET", f"{home}/labels", self._labels),
            ("POST", f"{home}/labels", self._create_label),
            ("GET", f"{home}/labels/(.+)", self._label),
            ("GET", f"{home}/milestones", self._milestones),
            ("GET", f"{home}/pulls", self._list_pulls),
            ("GET", f"{home}/pulls/{number}", self._pull),
            ("PATCH", f"{home}/pulls/{number}", self._edit_issue),
            ("GET", f"{home}/pulls/{number}/files", self._files),
            ("GET", f"{home}/pulls/{number}/commits", self._commits),
            ("GET", f"{home}/pulls/{number}/(?:reviews|comments)", _nothing),
            ("GET", f"{home}/pulls/{number}/merge", self._merged),
            ("PUT", f"{home}/pulls/{number}/merge", self._merge),
            ("GET", f"{home}/compare/(.+)[.]{{3}}(.+)", self._compare),
            ("GET", f"{home}/branches/main", self._main),
            ("GET", f"{home}/commits/([^/]+)", self._commit),
            ("GET", f"{home}/commits/([^/]+)/check-runs", self._check_runs),
            ("GET", f"{home}/actions/runs", _no_runs),
            ("GET", f"{home}/actions/workflows/[^/]+/runs", _no_runs),
            ("GET", f"{home}/rulesets", _nothing),
            ("GET", f"{home}/rules/branches/main", _nothing),
        ]

    def call(self, method: str, endpoint: str, fields: Item) -> Value:
        """Answer one request.

        Returns:
            The JSON value of the answer. None when the answer has no body.

        Raises:
            ServiceError: The endpoint does not exist here, or its handler refuses.
        """
        split = urlsplit(endpoint)
        query = {name: values[-1] for name, values in parse_qs(split.query).items()}
        path = split.path.strip("/").replace("{owner}/{repo}", SLUG)
        if method == "GET":
            query.update({name: str(value) for name, value in fields.items()})
        for wanted, pattern, handler in self.routes:
            match = re.fullmatch(pattern, path, re.IGNORECASE)
            if match and method == wanted:
                values = [unquote(value) for value in match.groups()]
                answer = handler(query if method == "GET" else fields, *values)
                return self._page(answer, query) if isinstance(answer, list) else answer
        raise ServiceError(404, "Not Found")

    @staticmethod
    def _page(rows: list[Value], query: Query) -> list[Value]:
        size = int(query.get("per_page") or len(rows) or 1)
        start = (int(query.get("page", 1)) - 1) * size
        return rows[start : start + size]

    def shown(self, item: Item) -> Item:
        return views.rest_issue(self.store, item)

    def search(self, text: str) -> list[Item]:
        """Find items for a search text with the qualifiers that the scripts use.

        Returns:
            The items, oldest first.

        Raises:
            ServiceError: The text holds a qualifier that no script here uses.
        """
        found = self.store.items()
        for name, value, bare in _WORD.findall(text):
            wanted = value.strip('"') if name else bare.strip('"').lower()
            if name not in _TESTS:
                raise ServiceError(422, f"search qualifier {name!r} is not served by this host")
            found = [item for item in found if _TESTS[name](item, wanted)]
        return found

    # Repository

    def _user(self, _: Query) -> Item:
        return views.rest_user(self.store.login)

    def _search_issues(self, query: Query) -> Item:
        if not query.get("q"):
            raise ServiceError(422, "Validation Failed")
        found = [self.shown(item) for item in self.search(query["q"])]
        return {"total_count": len(found), "incomplete_results": False, "items": found}

    def _repository(self, _: Query) -> Item:
        return {
            "full_name": SLUG,
            "name": "ai-agents",
            "owner": views.rest_user(self.store.login),
            "default_branch": "main",
            "private": False,
            "allow_squash_merge": True,
            "allow_merge_commit": False,
            "allow_rebase_merge": False,
            "allow_auto_merge": False,
            "delete_branch_on_merge": False,
            "squash_merge_commit_message": "PR_BODY",
            "permissions": {"push": True, "triage": True, "admin": False},
        }

    def _milestones(self, _: Query) -> list[Item]:
        titles = self.store.data["milestones"]
        return [{"title": t, "number": n, "state": "open"} for n, t in enumerate(titles, 1)]

    def _labels(self, _: Query) -> list[Item]:
        return self.labels()

    def labels(self) -> list[Item]:
        return [views.rest_label(self.store, name) for name in self.store.data["labels"]]

    def _label(self, _: Query, name: str) -> Item:
        if name not in self.store.data["labels"]:
            raise ServiceError(404, "Not Found")
        return views.rest_label(self.store, name)

    def _create_label(self, fields: Item) -> Item:
        shape = {"color": fields.get("color"), "description": fields.get("description", "")}
        self.store.data["labels"].setdefault(fields["name"], shape)
        return views.rest_label(self.store, fields["name"])

    # Issues

    def _list_issues(self, query: Query) -> list[Item]:
        state = query.get("state", "open")
        wanted = [name for name in query.get("labels", "").split(",") if name]
        found = [
            item
            for item in self.store.items()
            if state in {"all", item["state"]} and all(name in item["labels"] for name in wanted)
        ]
        return [self.shown(item) for item in reversed(found)]

    def _create_issue(self, fields: Item) -> Item:
        labels = _names(fields.get("labels") or [])
        item = self.store.create(fields["title"], fields.get("body", ""), labels)
        item["milestone"] = fields.get("milestone")
        return self.shown(item)

    def _issue(self, _: Query, number: str) -> Item:
        return self.shown(self.store.item(number))

    def _edit_issue(self, fields: Item, number: str) -> Item:
        item = self.store.item(number)
        self.store.edit(item, **{k: fields.get(k) for k in ("title", "body", "milestone")})
        if fields.get("state"):
            self.store.set_state(item, fields["state"], fields.get("state_reason"))
        return views.rest_pull(self.store, item) if item["pr"] else self.shown(item)

    def _comments(self, _: Query, number: str) -> list[Item]:
        return [views.rest_comment(row) for row in self.store.item(number)["comments"]]

    def _add_comment(self, fields: Item, number: str) -> Item:
        item, body = self.store.item(number), fields.get("body")
        if isinstance(body, str):
            return views.rest_comment(self.store.comment(item, body))
        raise ServiceError(422, 'Invalid request. "body" wasn\'t supplied.')

    def _comment(self, _: Query, comment_id: str) -> Item:
        return views.rest_comment(self.store.find_comment(comment_id))

    def _edit_comment(self, fields: Item, comment_id: str) -> Item:
        row = self.store.find_comment(comment_id)
        row["body"] = fields["body"]
        return views.rest_comment(row)

    def _labels_of(self, _: Query, number: str) -> list[Item]:
        return [views.rest_label(self.store, name) for name in self.store.item(number)["labels"]]

    def _add_labels(self, fields: Item, number: str) -> list[Item]:
        self.store.add_labels(self.store.item(number), _names(fields["labels"]))
        return self._labels_of({}, number)

    def _remove_label(self, _: Item, number: str, name: str) -> list[Item]:
        self.store.remove_label(self.store.item(number), name)
        return self._labels_of({}, number)

    def _events(self, _: Query, number: str) -> list[Item]:
        return [views.rest_event(self.store, row) for row in self.store.item(number)["events"]]

    def _blocked_by(self, _: Query, number: str) -> list[Item]:
        return [self._issue({}, str(n)) for n in self.store.item(number)["blocked_by"]]

    def _block(self, fields: Item, number: str) -> Item:
        item = self.store.item(number)
        other = self.store.item(int(fields["issue_id"]) // 10)
        if other["number"] not in item["blocked_by"]:
            item["blocked_by"].append(other["number"])
        return self.shown(item)

    # Pull requests

    def _list_pulls(self, query: Query) -> list[Item]:
        state = query.get("state", "open")
        head = query.get("head", "").rpartition(":")[2]
        found = [i for i in self.store.items() if i["pr"] and state in {"all", i["state"]}]
        return [views.rest_pull(self.store, i) for i in found if head in {"", i["pr"]["head"]}]

    # GitHub counts the files of a pull request in this answer only, not in a list of them.
    def _pull(self, _: Query, number: str) -> Item:
        item = self.store.item(number, pull=True)
        return {**views.rest_pull(self.store, item), **views.size(self.store, item)}

    def _files(self, _: Query, number: str) -> list[Item]:
        return views.files(self.store, self.store.item(number, pull=True))

    def _commits(self, _: Query, number: str) -> list[Item]:
        rows = views.commits(self.store, self.store.item(number, pull=True))
        return [self._commit({}, row["oid"]) for row in rows]

    def _merged(self, _: Query, number: str) -> None:
        if not self.store.item(number, pull=True)["pr"]["merged_at"]:
            raise ServiceError(404, "Not Found")

    def _merge(self, fields: Item, number: str) -> Item:
        if fields.get("merge_method", "squash") != "squash":
            raise ServiceError(405, "Only squash merges are allowed on this repository.")
        sha = self.store.merge(self.store.item(number, pull=True), fields.get("sha"))
        return {"sha": sha, "merged": True, "message": "Pull Request successfully merged"}

    # Commits

    def _commit(self, _: Query, ref: str) -> Item:
        node = views.commit_node(self.store, MAIN if ref == "main" else ref)
        if not node:
            raise ServiceError(422, f"No commit found for SHA: {ref}")
        return {"sha": node["oid"], "commit": {"message": node["message"]}, "html_url": ""}

    def _main(self, _: Query) -> Item:
        return {"name": "main", "commit": self._commit({}, "main"), "protected": True}

    def _compare(self, _: Query, base: str, head: str) -> Item:
        left, right = (self._commit({}, ref)["sha"] for ref in (base, head))
        return views.comparison(self.store, left, right)

    def _check_runs(self, _: Query, ref: str) -> Item:
        self._commit({}, ref)
        run = views.check_run()
        row = {"name": run["name"], "status": "completed", "conclusion": "success"}
        return {"total_count": 1, "check_runs": [row]}


def _is(item: Item, wanted: str) -> bool:
    pull = item["pr"]
    kinds: dict[str, bool] = {
        "pr": bool(pull),
        "pull-request": bool(pull),
        "issue": not pull,
        "open": item["state"] == "open",
        "closed": item["state"] == "closed",
        "merged": bool(pull and pull["merged_at"]),
    }
    return kinds.get(wanted, False)


def _merged_since(item: Item, wanted: str) -> bool:
    if not wanted.startswith(">=") or not item["pr"]:
        return False
    merged = str(item["pr"]["merged_at"] or "")
    return bool(merged[: len(wanted) - 2] >= wanted[2:])


def _pull_has(field: str) -> Test:
    return lambda item, wanted: bool(item["pr"] and item["pr"][field] == wanted)


_TESTS: dict[str, Test] = {
    "": lambda item, word: word in f"{item['title']}\n{item['body']}".lower(),
    "is": _is,
    "type": _is,
    "state": lambda item, wanted: item["state"] == wanted,
    "label": lambda item, wanted: wanted in item["labels"],
    "-label": lambda item, wanted: wanted not in item["labels"],
    "base": _pull_has("base"),
    "head": _pull_has("head"),
    "merged": _merged_since,
    "in": lambda _, __: True,
    "repo": lambda _, wanted: wanted.lower() == SLUG,
    "author": lambda item, wanted: wanted in {"@me", item["login"]},
    "no": lambda item, wanted: not item.get(wanted),
}
